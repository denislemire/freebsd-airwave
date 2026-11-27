// SPDX-License-Identifier: BSD-2-Clause
#include "airwave.h"
#include <sys/resource.h>
#include <sys/stat.h>

#ifndef SOCKET_DIR
#define SOCKET_DIR "/var/run/wpa_supplicant"
#endif
#ifndef PROFILE_STORE
#define PROFILE_STORE "/var/db/airwave-service/networks.json"
#endif
static Backend backend = {.socket_dir = SOCKET_DIR, .store = PROFILE_STORE};
static gboolean busy;
static GMainLoop *loop;
static const char xml[] =
    "<node><interface name='" BUS "'>"
    "<method name='Snapshot'><arg type='b' direction='in'/><arg type='s' "
    "direction='out'/></method>"
    "<method name='Connect'><arg type='s' direction='in'/><arg type='s' "
    "direction='in'/>"
    "<arg type='s' direction='in'/><arg type='b' direction='in'/><arg type='s' "
    "direction='out'/></method>"
    "</interface></node>";

static void work(GTask *task, gpointer source, gpointer data,
                 GCancellable *cancel) {
  GDBusMethodInvocation *inv = data;
  GVariant *args = g_dbus_method_invocation_get_parameters(inv);
  g_autoptr(GError) error = NULL;
  g_autoptr(Json) reply = NULL;
  if (restore(&backend, &error)) {
    if (!strcmp(g_dbus_method_invocation_get_method_name(inv), "Snapshot")) {
      gboolean scan;
      g_variant_get(args, "(b)", &scan);
      reply = snapshot(&backend, scan, &error);
    } else {
      const char *hex, *kind, *password;
      gboolean remember;
      g_variant_get(args, "(&s&s&sb)", &hex, &kind, &password, &remember);
      reply = join_network(&backend, hex, kind, password, remember, &error);
    }
  }
  if (reply)
    g_task_return_pointer(task, g_strdup(json_object_to_json_string(reply)),
                          g_free);
  else
    g_task_return_error(task, g_steal_pointer(&error));
}

static void finished(GObject *source, GAsyncResult *result, gpointer data) {
  g_autoptr(GError) error = NULL;
  g_autofree char *reply = g_task_propagate_pointer(G_TASK(result), &error);
  if (reply)
    g_dbus_method_invocation_return_value(data, g_variant_new("(s)", reply));
  else
    g_dbus_method_invocation_return_dbus_error(data, BUS ".Failed",
                                               error->message);
  busy = FALSE;
}

static void authorized(GObject *source, GAsyncResult *result, gpointer data) {
  g_autoptr(GVariant) reply =
      g_dbus_connection_call_finish(G_DBUS_CONNECTION(source), result, NULL);
  gboolean allow = FALSE;
  if (reply) {
    g_autoptr(GVariant) decision = g_variant_get_child_value(reply, 0);
    g_variant_get_child(decision, 0, "b", &allow);
  }
  if (!allow) {
    g_dbus_method_invocation_return_dbus_error(
        data, BUS ".NotAuthorized", "Wi-Fi access was not authorized.");
    busy = FALSE;
    return;
  }
  g_autoptr(GTask) task = g_task_new(NULL, NULL, finished, data);
  g_task_set_task_data(task, data, NULL);
  g_task_run_in_thread(task, work);
}

static void method_call(GDBusConnection *bus, const char *sender,
                        const char *path, const char *iface, const char *method,
                        GVariant *args, GDBusMethodInvocation *inv,
                        gpointer data) {
  if (busy) {
    g_dbus_method_invocation_return_dbus_error(
        inv, BUS ".Busy", "A wireless operation is in progress.");
    return;
  }
  busy = TRUE;
  GVariantBuilder subject;
  g_variant_builder_init(&subject, G_VARIANT_TYPE_VARDICT);
  g_variant_builder_add(&subject, "{sv}", "name", g_variant_new_string(sender));
  const char *action = !strcmp(method, "Connect")
                           ? "org.freebsd.airwave.connect"
                           : "org.freebsd.airwave.read";
  g_dbus_connection_call(bus, "org.freedesktop.PolicyKit1",
                         "/org/freedesktop/PolicyKit1/Authority",
                         "org.freedesktop.PolicyKit1.Authority",
                         "CheckAuthorization",
                         g_variant_new("((sa{sv})sa{ss}us)", "system-bus-name",
                                       &subject, action, NULL, 1u, ""),
                         G_VARIANT_TYPE("((bba{ss}))"), G_DBUS_CALL_FLAGS_NONE,
                         120000, NULL, authorized, inv);
}

static void lost(GDBusConnection *bus, const char *name, gpointer data) {
  g_main_loop_quit(loop);
}

int main(void) {
  if (!getuid() || !geteuid() || getuid() != geteuid() ||
      getgid() != getegid()) {
    g_printerr("airwaved requires an unprivileged service account.\n");
    return 1;
  }
  struct rlimit limit = {0, 0};
  if (setrlimit(RLIMIT_CORE, &limit))
    return 1;
  umask(077);
  backend.interface = g_getenv("AIRWAVE_INTERFACE");
  if (!backend.interface)
    backend.interface = "wlan0";
  if (!g_regex_match_simple("^[A-Za-z][A-Za-z0-9_]{0,14}\\z", backend.interface,
                            0, 0))
    return 1;
  g_autoptr(GError) error = NULL;
  g_autoptr(GDBusConnection) bus =
      g_bus_get_sync(G_BUS_TYPE_SYSTEM, NULL, &error);
  g_autoptr(GDBusNodeInfo) info = g_dbus_node_info_new_for_xml(xml, NULL);
  static const GDBusInterfaceVTable vtable = {.method_call = method_call};
  if (!bus || !g_dbus_connection_register_object(bus, PATH, info->interfaces[0],
                                                 &vtable, NULL, NULL, &error)) {
    g_printerr("Cannot register wireless service.\n");
    return 1;
  }
  loop = g_main_loop_new(NULL, FALSE);
  guint owner = g_bus_own_name_on_connection(
      bus, BUS, G_BUS_NAME_OWNER_FLAGS_DO_NOT_QUEUE, NULL, lost, NULL, NULL);
  g_main_loop_run(loop);
  g_bus_unown_name(owner);
  return 1;
}
