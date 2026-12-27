// SPDX-License-Identifier: BSD-2-Clause
#define main airwave_main
#include "../src/app.c"
#undef main

static const struct {
  const char *locale, *status, *preview;
} cases[] = {
    {"C.UTF-8", "Connected to Workshop", "dist/airwave-preview.png"},
    {"pt_BR.UTF-8", "Conectado a Workshop", "dist/airwave-preview-pt_BR.png"},
};
static const char *preview;

static gboolean capture(gpointer data) {
  GtkSnapshot *shot = gtk_snapshot_new();
  g_autoptr(GdkPaintable) paint = gtk_widget_paintable_new(GTK_WIDGET(window));
  gdk_paintable_snapshot(paint, shot, gtk_widget_get_width(GTK_WIDGET(window)),
                         gtk_widget_get_height(GTK_WIDGET(window)));
  g_autoptr(GskRenderNode) node = gtk_snapshot_free_to_node(shot);
  g_autoptr(GskRenderer) renderer =
      gsk_renderer_new_for_surface(gtk_native_get_surface(GTK_NATIVE(window)));
  g_autoptr(GdkTexture) image =
      gsk_renderer_render_texture(renderer, node, NULL);
  g_assert_true(gdk_texture_save_to_png(image, preview));
  gsk_renderer_unrealize(renderer);
  g_main_loop_quit(data);
  return G_SOURCE_REMOVE;
}

int main(int argc, char **argv) {
  // Pass any argument to render the translated interface.
  guint language = argc > 1;
  preview = cases[language].preview;
  g_setenv("LC_ALL", cases[language].locale, TRUE);
  g_unsetenv("LANGUAGE");
  init_translations();
  // Direct rendering on synthetic data. Never contact a live system bus.
  g_setenv("DBUS_SYSTEM_BUS_ADDRESS", "unix:path=/nonexistent", TRUE);
  g_autoptr(AdwApplication) app =
      adw_application_new("org.freebsd.Airwave.Test", G_APPLICATION_NON_UNIQUE);
  g_assert_true(g_application_register(G_APPLICATION(app), NULL, NULL));
  activate(GTK_APPLICATION(app));
  g_autoptr(Json) view = json_tokener_parse(
      "{\"state\":\"COMPLETED\",\"ssid\":\"Workshop\",\"networks\":["
      "{\"name\":\"Workshop\",\"ssid_hex\":\"57\",\"security\":\"wpa2\","
      "\"connected\":true},"
      "{\"name\":\"<b>Coffee & "
      "Code</b>\",\"ssid_hex\":\"43\",\"security\":\"open\"}]}");
  render(view);
  g_assert_cmpuint(rows->len, ==, 2);
  AdwPreferencesRow *row = g_ptr_array_index(rows, 1);
  g_assert_false(adw_preferences_row_get_use_markup(row));
  g_assert_cmpstr(adw_preferences_row_get_title(row), ==,
                  "<b>Coffee & Code</b>");
  g_assert_cmpstr(gtk_label_get_text(message), ==, cases[language].status);
  g_assert_cmpstr(localized(""), ==, "");
  g_assert_cmpstr(localized("Unknown failure"), ==, "Unknown failure");
  g_assert_false(gtk_list_box_row_get_activatable(g_ptr_array_index(rows, 0)));
  g_mkdir_with_parents("dist", 0755);
  g_autoptr(GMainLoop) wait = g_main_loop_new(NULL, FALSE);
  g_timeout_add(1000, capture, wait);
  g_main_loop_run(wait);
  return 0;
}
