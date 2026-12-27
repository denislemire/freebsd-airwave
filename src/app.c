// SPDX-License-Identifier: BSD-2-Clause
#include "airwave.h"
#include <adwaita.h>
#include <glib/gi18n.h>
#include <locale.h>
#include <sys/resource.h>
#define DOMAIN "freebsd-airwave"

static GtkWindow *window;
static AdwPreferencesGroup *group;
static GtkLabel *message;
static GtkWidget *refresh_button, *spinner;
static GPtrArray *rows;
static const char *target, *target_kind;
static gboolean pending;
static void request(const char *, GVariant *);
static void join(Json *, gboolean);

static void init_translations(void) {
  setlocale(LC_ALL, "");
  bindtextdomain(DOMAIN, LOCALEDIR);
  bind_textdomain_codeset(DOMAIN, "UTF-8");
  textdomain(DOMAIN);
}

// The daemon does not know the user's language, so translate its messages here.
// An empty msgid would return the catalog header.
static const char *localized(const char *text) {
  return *text ? _(text) : text;
}

static void refresh(void) { request("Snapshot", g_variant_new("(b)", TRUE)); }

static void connect_network(Json *network, const char *password,
                            gboolean remember) {
  gtk_label_set_text(message, _("Joining network…"));
  request("Connect",
          g_variant_new("(sssb)", string_field(network, "ssid_hex"),
                        string_field(network, "security"), password, remember));
}

typedef struct {
  Json *network;
  GtkEditable *password;
  GtkCheckButton *remember;
} Dialog;

static void response(AdwMessageDialog *dialog, const char *choice, Dialog *d) {
  if (!strcmp(choice, "join"))
    connect_network(d->network,
                    d->password ? gtk_editable_get_text(d->password) : "",
                    gtk_check_button_get_active(d->remember));
  if (d->password)
    gtk_editable_set_text(d->password, "");
}

static void dialog_free(gpointer data) {
  Dialog *d = data;
  json_object_put(d->network);
  g_free(d);
}

static void password_changed(GtkEditable *entry, AdwMessageDialog *dialog) {
  const char *s = gtk_editable_get_text(entry);
  adw_message_dialog_set_response_enabled(
      dialog, "join", strlen(s) >= 8 && strlen(s) <= 63 && g_str_is_ascii(s));
}

static void join(Json *network, gboolean edit) {
  const char *kind = string_field(network, "security");
  if (pending || bool_field(network, "connected") ||
      !strcmp(kind, "unsupported"))
    return;
  if (bool_field(network, "saved") && !edit) {
    connect_network(network, "", FALSE);
    return;
  }
  gboolean secure = !strcmp(kind, "wpa2");
  g_autofree char *heading =
      g_strdup_printf(_("Join %s?"), string_field(network, "name"));
  AdwMessageDialog *dialog = ADW_MESSAGE_DIALOG(adw_message_dialog_new(
      window, heading,
      secure ? _("Enter the Wi-Fi password.")
             : _("This open network does not encrypt your traffic.")));
  adw_message_dialog_set_heading_use_markup(dialog, FALSE);
  Dialog *d = g_new0(Dialog, 1);
  d->network = json_object_get(network);
  g_object_set_data_full(G_OBJECT(dialog), "inputs", d, dialog_free);
  GtkBox *box = GTK_BOX(gtk_box_new(GTK_ORIENTATION_VERTICAL, 12));
  if (secure) {
    GtkWidget *entry = gtk_password_entry_new();
    gtk_password_entry_set_show_peek_icon(GTK_PASSWORD_ENTRY(entry), TRUE);
    gtk_box_append(box, entry);
    d->password = GTK_EDITABLE(entry);
    g_signal_connect(entry, "changed", G_CALLBACK(password_changed), dialog);
  }
  d->remember = GTK_CHECK_BUTTON(
      gtk_check_button_new_with_label(_("Remember this network")));
  gtk_check_button_set_active(d->remember, TRUE);
  gtk_box_append(box, GTK_WIDGET(d->remember));
  adw_message_dialog_set_extra_child(dialog, GTK_WIDGET(box));
  adw_message_dialog_add_responses(dialog, "cancel", _("Cancel"), "join",
                                   _("Join Network"), NULL);
  adw_message_dialog_set_response_appearance(dialog, "join",
                                             ADW_RESPONSE_SUGGESTED);
  adw_message_dialog_set_response_enabled(dialog, "join", !secure);
  adw_message_dialog_set_default_response(dialog, "join");
  adw_message_dialog_set_close_response(dialog, "cancel");
  g_signal_connect(dialog, "response", G_CALLBACK(response), d);
  gtk_window_present(GTK_WINDOW(dialog));
}

static void activate_row(AdwActionRow *row, Json *n) { join(n, FALSE); }
static void edit_row(GtkButton *button, Json *n) { join(n, TRUE); }
static void release_json(gpointer data) { json_object_put(data); }

static void render(Json *view) {
  Json *networks = field(view, "networks");
  if (!json_object_is_type(networks, json_type_array) ||
      !string_field(view, "state") || !string_field(view, "ssid")) {
    gtk_label_set_text(message, _("Invalid wireless service response."));
    return;
  }
  for (guint i = 0; i < rows->len; i++)
    adw_preferences_group_remove(group, g_ptr_array_index(rows, i));
  g_ptr_array_set_size(rows, 0);
  g_autofree char *status =
      !strcmp(string_field(view, "state"), "COMPLETED")
          ? g_strdup_printf(_("Connected to %s"), string_field(view, "ssid"))
          : g_strdup(_("Choose a network to connect"));
  g_autofree char *label =
      bool_field(view, "scan_requested")
          ? g_strconcat(status, "\n",
                        _("Showing latest available scan results."), NULL)
          : g_strdup(status);
  gtk_label_set_text(message, label);
  Json *selected = NULL;
  guint matches = 0;
  for (size_t i = 0; i < json_object_array_length(networks); i++) {
    Json *n = json_object_array_get_idx(networks, i);
    const char *kind = string_field(n, "security"),
               *name = string_field(n, "name"),
               *hex = string_field(n, "ssid_hex");
    if (!kind || !name || !hex)
      continue;
    gboolean connected = bool_field(n, "connected"),
             saved = bool_field(n, "saved");
    gboolean open = !strcmp(kind, "open"), secure = !strcmp(kind, "wpa2");
    // Translators: These describe a network, as in "Saved · 5 GHz".
    const char *detail = connected ? _("Connected")
                         : saved   ? _("Saved")
                         : secure  ? _("Password protected")
                         : open    ? _("Open · traffic is not encrypted")
                                   : _("Security type not supported yet");
    int freq = int_field(n, "frequency"), strength = int_field(n, "signal");
    g_autofree char *sub = g_strdup_printf("%s · %s", detail,
                                           freq >= 5925   ? _("6 GHz")
                                           : freq >= 4900 ? _("5 GHz")
                                                          : _("2.4 GHz"));
    g_autofree char *icon = g_strdup_printf(
        "network-wireless-signal-%s-symbolic", strength >= 75   ? "excellent"
                                               : strength >= 50 ? "good"
                                               : strength >= 25 ? "ok"
                                                                : "weak");
    AdwActionRow *row = ADW_ACTION_ROW(adw_action_row_new());
    adw_preferences_row_set_use_markup(ADW_PREFERENCES_ROW(row), FALSE);
    adw_preferences_row_set_title(ADW_PREFERENCES_ROW(row), name);
    adw_action_row_set_subtitle(row, sub);
    adw_action_row_add_prefix(row, gtk_image_new_from_icon_name(icon));
    if (connected || !open)
      adw_action_row_add_suffix(
          row, gtk_image_new_from_icon_name(
                   connected ? "object-select-symbolic"
                             : "network-wireless-encrypted-symbolic"));
    if (!connected && saved && secure) {
      GtkWidget *edit = gtk_button_new_from_icon_name("document-edit-symbolic");
      gtk_widget_set_tooltip_text(edit, _("Enter a different password"));
      gtk_widget_set_valign(edit, GTK_ALIGN_CENTER);
      gtk_widget_add_css_class(edit, "flat");
      g_signal_connect(edit, "clicked", G_CALLBACK(edit_row), n);
      adw_action_row_add_suffix(row, edit);
    }
    gtk_list_box_row_set_activatable(GTK_LIST_BOX_ROW(row),
                                     !connected && (open || secure));
    g_object_set_data_full(G_OBJECT(row), "network", json_object_get(n),
                           release_json);
    g_signal_connect(row, "activated", G_CALLBACK(activate_row), n);
    adw_preferences_group_add(group, GTK_WIDGET(row));
    g_ptr_array_add(rows, row);
    if (target && !strcmp(target, hex) &&
        (!target_kind || !strcmp(target_kind, kind))) {
      selected = n;
      matches++;
    }
  }
  if (!rows->len)
    gtk_label_set_text(
        message, _("No visible networks yet. Refresh to scan nearby Wi-Fi."));
  target = NULL;
  if (matches == 1)
    join(selected, FALSE);
}

static void set_pending(gboolean value) {
  pending = value;
  gtk_widget_set_sensitive(refresh_button, !value);
  gtk_widget_set_sensitive(GTK_WIDGET(group), !value);
  gtk_widget_set_visible(spinner, value);
  gtk_spinner_set_spinning(GTK_SPINNER(spinner), value);
}

static void done(GObject *source, GAsyncResult *result, gpointer data) {
  g_autoptr(GError) error = NULL;
  g_autoptr(GVariant) reply =
      g_dbus_connection_call_finish(G_DBUS_CONNECTION(source), result, &error);
  if (!window)
    return;
  set_pending(FALSE);
  if (!reply) {
    g_dbus_error_strip_remote_error(error);
    gtk_label_set_text(message, localized(error->message));
    return;
  }
  const char *text;
  g_variant_get(reply, "(&s)", &text);
  g_autoptr(Json) json = json_tokener_parse(text);
  if (!json_object_is_type(json, json_type_object))
    gtk_label_set_text(message, _("Invalid wireless service response."));
  else if (!strcmp(data, "Snapshot"))
    render(json);
  else
    request("Snapshot", g_variant_new("(b)", FALSE));
}

static GDBusConnection *connection;
static void request(const char *method, GVariant *params) {
  g_autoptr(GVariant) args = g_variant_ref_sink(params);
  if (pending)
    return;
  if (!connection) {
    gtk_label_set_text(message, _("Wireless system bus unavailable."));
    return;
  }
  set_pending(TRUE);
  g_dbus_connection_call(connection, BUS, PATH, BUS, method, args,
                         G_VARIANT_TYPE("(s)"), G_DBUS_CALL_FLAGS_NONE, 180000,
                         NULL, done, (gpointer)method);
}

static void bus_ready(GObject *source, GAsyncResult *result, gpointer unused) {
  connection = g_bus_get_finish(result, NULL);
  if (window)
    request("Snapshot", g_variant_new("(b)", FALSE));
}

static void activate(GtkApplication *app) {
  if (window) {
    gtk_window_present(window);
    return;
  }
  window = GTK_WINDOW(adw_application_window_new(app));
  g_object_add_weak_pointer(G_OBJECT(window), (gpointer *)&window);
  gtk_window_set_title(window, "Airwave");
  gtk_window_set_default_size(window, 440, 560);
  AdwToolbarView *toolbar = ADW_TOOLBAR_VIEW(adw_toolbar_view_new());
  AdwHeaderBar *header = ADW_HEADER_BAR(adw_header_bar_new());
  refresh_button = gtk_button_new_from_icon_name("view-refresh-symbolic");
  gtk_widget_set_tooltip_text(refresh_button, _("Refresh networks"));
  g_signal_connect_swapped(refresh_button, "clicked", G_CALLBACK(refresh),
                           NULL);
  adw_header_bar_pack_end(header, refresh_button);
  adw_toolbar_view_add_top_bar(toolbar, GTK_WIDGET(header));
  GtkBox *box = GTK_BOX(gtk_box_new(GTK_ORIENTATION_VERTICAL, 18));
  g_object_set(box, "margin-start", 24, "margin-end", 24, "margin-top", 18,
               "margin-bottom", 24, NULL);
  GtkWidget *icon = gtk_image_new_from_icon_name("network-wireless-symbolic");
  gtk_image_set_pixel_size(GTK_IMAGE(icon), 48);
  gtk_box_append(box, icon);
  GtkWidget *title = gtk_label_new(_("Wi-Fi"));
  gtk_widget_add_css_class(title, "title-1");
  gtk_box_append(box, title);
  message = GTK_LABEL(gtk_label_new(_("Finding nearby networks…")));
  gtk_label_set_wrap(message, TRUE);
  gtk_label_set_xalign(message, 0);
  gtk_box_append(box, GTK_WIDGET(message));
  spinner = gtk_spinner_new();
  gtk_widget_set_visible(spinner, FALSE);
  gtk_box_append(box, spinner);
  group = ADW_PREFERENCES_GROUP(adw_preferences_group_new());
  adw_preferences_group_set_title(group, _("Nearby networks"));
  gtk_box_append(box, GTK_WIDGET(group));
  rows = g_ptr_array_new();
  GtkWidget *scroller = gtk_scrolled_window_new();
  gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(scroller),
                                 GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
  gtk_scrolled_window_set_child(GTK_SCROLLED_WINDOW(scroller), GTK_WIDGET(box));
  adw_toolbar_view_set_content(toolbar, scroller);
  adw_application_window_set_content(ADW_APPLICATION_WINDOW(window),
                                     GTK_WIDGET(toolbar));
  gtk_window_present(window);
  g_bus_get(G_BUS_TYPE_SYSTEM, NULL, bus_ready, NULL);
}

int main(int argc, char **argv) {
  if (!getuid() || !geteuid() || getuid() != geteuid() ||
      getgid() != getegid()) {
    g_printerr("Run Airwave as your desktop user.\n");
    return 1;
  }
  struct rlimit limit = {0, 0};
  if (setrlimit(RLIMIT_CORE, &limit))
    return 1;
  init_translations();
  if (argc == 2 || argc == 3)
    target = argv[1];
  if (argc == 3)
    target_kind = argv[2];
  g_autoptr(AdwApplication) app =
      adw_application_new("org.freebsd.Airwave", G_APPLICATION_NON_UNIQUE);
  g_signal_connect(app, "activate", G_CALLBACK(activate), NULL);
  return g_application_run(G_APPLICATION(app), 1, argv);
}
