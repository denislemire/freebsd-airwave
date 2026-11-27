// SPDX-License-Identifier: BSD-2-Clause
#include "airwave.h"
#include <errno.h>
#include <openssl/evp.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>

static gboolean fail(GError **error, const char *message) {
  g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_FAILED, message);
  return FALSE;
}

gboolean valid_hex(const char *s, size_t min, size_t max) {
  if (!s)
    return FALSE;
  size_t n = strlen(s);
  return n >= min && n <= max && !(n % 2) && strspn(s, "0123456789abcdef") == n;
}

static gboolean numeric(const char *s) {
  return s && *s && strlen(s) <= 10 && strspn(s, "0123456789") == strlen(s);
}

static char *request(Backend *b, const char *cmd, GError **error) {
  struct sockaddr_un local = {.sun_family = AF_UNIX},
                     peer = {.sun_family = AF_UNIX};
  struct timeval timeout = {.tv_sec = 3};
  char tmp[] = "/tmp/airwave.XXXXXXXX";
  char *result = NULL;
  if (!mkdtemp(tmp))
    goto unavailable;
  g_snprintf(local.sun_path, sizeof local.sun_path, "%s/ctl", tmp);
  int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
  if (fd < 0)
    goto cleanup;
  if (g_snprintf(peer.sun_path, sizeof peer.sun_path, "%s/%s", b->socket_dir,
                 b->interface) >= (int)sizeof peer.sun_path ||
      setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout) ||
      setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof timeout) ||
      bind(fd, (struct sockaddr *)&local, sizeof local) ||
      connect(fd, (struct sockaddr *)&peer, sizeof peer) ||
      send(fd, cmd, strlen(cmd), 0) != (ssize_t)strlen(cmd))
    goto cleanup;
  // An extra byte distinguishes an oversized (possibly truncated) reply.
  result = g_malloc(262145);
  ssize_t n = recv(fd, result, 262145, 0);
  if (n < 0 || n > 262144 || memchr(result, 0, n)) {
    g_clear_pointer(&result, g_free);
  } else {
    while (n && result[n - 1] == '\n')
      n--;
    result[n] = 0;
    if (g_str_has_prefix(result, "FAIL") ||
        g_str_has_prefix(result, "UNKNOWN COMMAND"))
      g_clear_pointer(&result, g_free);
  }
cleanup:
  if (fd >= 0)
    close(fd);
  unlink(local.sun_path);
  rmdir(tmp);
  if (result)
    return result;
unavailable:
  fail(error, "Wireless control socket unavailable or request rejected.");
  return NULL;
}

static gboolean command(Backend *b, GError **error, const char *format, ...)
    G_GNUC_PRINTF(3, 4);
static gboolean command(Backend *b, GError **error, const char *format, ...) {
  va_list ap;
  va_start(ap, format);
  g_autofree char *cmd = g_strdup_vprintf(format, ap);
  va_end(ap);
  g_autofree char *reply = request(b, cmd, error);
  explicit_bzero(cmd, strlen(cmd));
  return reply && (g_str_equal(reply, "OK") ||
                   fail(error, "Unexpected wireless response."));
}

// Convert printf-encoded supplicant bytes once. Identity is always hexadecimal.
static char *ssid_hex(const char *s, char **display) {
  guint8 bytes[32];
  size_t n = 0;
  while (*s && n < sizeof bytes) {
    guint8 c = *s++;
    if (c == '\\' && *s) {
      const char *escapes = "nret\\\"";
      const char *p = strchr(escapes, *s);
      if (p) {
        c = "\n\r\033\t\\\""[p - escapes];
        s++;
      } else if (*s == 'x' && g_ascii_isxdigit(s[1]) &&
                 g_ascii_isxdigit(s[2])) {
        c = 16 * g_ascii_xdigit_value(s[1]) + g_ascii_xdigit_value(s[2]);
        s += 3;
      }
    }
    bytes[n++] = c;
  }
  if (*s || !n)
    return NULL;
  char hex[65];
  for (size_t i = 0; i < n; i++)
    g_snprintf(hex + 2 * i, 3, "%02x", bytes[i]);
  if (display) {
    g_autofree char *utf = g_utf8_make_valid((char *)bytes, n);
    GString *text = g_string_new(NULL);
    for (char *p = utf; *p; p = g_utf8_next_char(p)) {
      gunichar c = g_utf8_get_char(p);
      g_string_append_unichar(
          text,
          g_unichar_isprint(c) && c != 0x2028 && c != 0x2029 ? c : 0xfffd);
    }
    *display = g_string_free(text, FALSE);
  }
  return g_strdup(hex);
}

static char *value(const char *lines, const char *key) {
  g_auto(GStrv) list = g_strsplit(lines, "\n", -1);
  for (char **p = list; *p; p++)
    if (g_str_has_prefix(*p, key))
      return g_strdup(*p + strlen(key));
  return g_strdup("");
}

static const char *security(const char *flags) {
  // Unknown capability combinations require explicit support.
  if (g_regex_match_simple("^((\\[ESS\\]|\\[WPS\\])*)\\z", flags, 0, 0) &&
      strstr(flags, "[ESS]"))
    return "open";
  if (g_regex_match_simple("^(\\[(WPA2|RSN)-PSK(\\+SAE)?-(CCMP|TKIP)([+]CCMP|[+"
                           "]TKIP)?\\])(\\[ESS\\]|\\[WPS\\])*\\z",
                           flags, 0, 0))
    return "wpa2";
  return "unsupported";
}

static Json *profiles(Backend *b, GError **error) {
  g_autofree char *reply = request(b, "LIST_NETWORKS", error);
  if (!reply)
    return NULL;
  g_auto(GStrv) lines = g_strsplit(reply, "\n", -1);
  Json *array = json_object_new_array();
  for (size_t i = 1; lines[0] && lines[i]; i++) {
    g_auto(GStrv) f = g_strsplit(lines[i], "\t", -1);
    if (g_strv_length(f) != 4 || !numeric(f[0]))
      continue;
    g_autofree char *hex = ssid_hex(f[1], NULL);
    g_autofree char *cmd = g_strdup_printf("GET_NETWORK %s key_mgmt", f[0]);
    g_autofree char *key = request(b, cmd, NULL);
    const char *kind = "unsupported";
    if (g_strcmp0(key, "NONE") == 0) {
      // NONE can also mean static WEP. Only reuse open profiles we provisioned.
      g_autofree char *query = g_strdup_printf("GET_NETWORK %s id_str", f[0]);
      g_autofree char *marker = request(b, query, NULL);
      if (marker &&
          g_regex_match_simple("^\"airwave_[a-f0-9]{32}\"\\z", marker, 0, 0))
        kind = "open";
    } else if (key) {
      g_auto(GStrv) keys = g_strsplit(key, " ", -1);
      if (g_strv_contains((const char *const *)keys, "WPA-PSK")) {
        g_autofree char *query = g_strdup_printf("GET_NETWORK %s proto", f[0]);
        g_autofree char *proto = request(b, query, NULL);
        if (!g_strcmp0(proto, "RSN"))
          kind = "wpa2";
      }
    }
    Json *item = json_object_new_object();
    put_string(item, "id", f[0]);
    put_string(item, "ssid_hex", hex ? hex : "");
    put_string(item, "security", kind);
    put_bool(item, "current", strstr(f[3], "[CURRENT]") != NULL);
    put_bool(item, "disabled", strstr(f[3], "[DISABLED]") != NULL);
    json_object_array_add(array, item);
  }
  return array;
}

static int compare(const void *left, const void *right) {
  Json *a = *(Json *const *)left, *b = *(Json *const *)right;
  int diff = bool_field(b, "connected") - bool_field(a, "connected");
  if (!diff)
    diff = bool_field(b, "saved") - bool_field(a, "saved");
  if (!diff)
    diff = int_field(b, "signal") - int_field(a, "signal");
  return diff ? diff : strcmp(string_field(a, "name"), string_field(b, "name"));
}

Json *snapshot(Backend *b, gboolean scan, GError **error) {
  if (scan) {
    if (!command(b, error, "SCAN"))
      return NULL;
    g_usleep(3 * G_USEC_PER_SEC);
  }
  g_autofree char *status = request(b, "STATUS", error);
  if (!status)
    return NULL;
  g_autoptr(Json) saved = profiles(b, error);
  if (!saved)
    return NULL;
  g_autofree char *reply = request(b, "SCAN_RESULTS", error);
  if (!reply)
    return NULL;
  g_autofree char *state = value(status, "wpa_state=");
  g_autofree char *encoded = value(status, "ssid=");
  g_autofree char *display = NULL;
  g_autofree char *current = ssid_hex(encoded, &display);
  g_autofree char *key = value(status, "key_mgmt=");
  const char *current_kind = !strcmp(key, "NONE")       ? "open"
                             : !strcmp(key, "WPA2-PSK") ? "wpa2"
                                                        : "unsupported";
  Json *result = json_object_new_object(), *networks = json_object_new_array();
  json_object_object_add(result, "networks", networks);
  put_string(result, "ssid", display ? display : "");
  put_string(result, "state", *state ? state : "UNKNOWN");
  put_string(result, "interface", b->interface);
  put_bool(result, "scan_requested", scan);
  g_autoptr(GHashTable) seen =
      g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
  g_auto(GStrv) lines = g_strsplit(reply, "\n", -1);
  for (size_t i = 1; lines[0] && lines[i]; i++) {
    g_auto(GStrv) f = g_strsplit(lines[i], "\t", 5);
    gint64 freq, dbm;
    if (g_strv_length(f) != 5 ||
        !g_ascii_string_to_signed(f[1], 10, 1, 100000, &freq, NULL) ||
        !g_ascii_string_to_signed(f[2], 10, -200, 100, &dbm, NULL))
      continue;
    g_autofree char *name = NULL, *hex = ssid_hex(f[4], &name);
    if (!hex)
      continue;
    const char *kind = security(f[3]);
    g_autofree char *identity = g_strconcat(hex, "/", kind, NULL);
    Json *item = g_hash_table_lookup(seen, identity);
    if (item && int_field(item, "dbm") >= dbm)
      continue;
    if (!item) {
      item = json_object_new_object();
      json_object_array_add(networks, item);
      g_hash_table_insert(seen, g_steal_pointer(&identity), item);
    }
    put_string(item, "ssid_hex", hex);
    put_string(item, "name", name);
    put_string(item, "security", kind);
    put_int(item, "frequency", freq);
    put_int(item, "dbm", dbm);
    put_int(item, "signal", CLAMP(2 * (dbm + 100), 0, 100));
    put_bool(item, "connected",
             !g_strcmp0(current, hex) && !strcmp(kind, current_kind) &&
                 !strcmp(state, "COMPLETED"));
    gboolean known = FALSE;
    for (size_t j = 0; j < json_object_array_length(saved); j++) {
      Json *p = json_object_array_get_idx(saved, j);
      if (!strcmp(hex, string_field(p, "ssid_hex")) &&
          !strcmp(kind, string_field(p, "security")))
        known = strcmp(kind, "unsupported") != 0;
    }
    put_bool(item, "saved", known);
  }
  json_object_array_sort(networks, compare);
  return result;
}

static Json *load_store(Backend *b, GError **error) {
  g_autofree char *contents = NULL;
  g_autoptr(GError) local = NULL;
  if (!g_file_get_contents(b->store, &contents, NULL, &local)) {
    if (g_error_matches(local, G_FILE_ERROR, G_FILE_ERROR_NOENT))
      return json_object_new_object();
  } else {
    Json *data = json_tokener_parse(contents);
    explicit_bzero(contents, strlen(contents));
    if (json_object_is_type(data, json_type_object))
      return data;
    json_object_put(data);
  }
  fail(error, "Cannot read private profile store.");
  return NULL;
}

static gboolean valid_profile(const char *hex, const char *kind,
                              const char *psk, const char *marker) {
  return valid_hex(hex, 2, 64) && marker &&
         g_str_has_prefix(marker, "airwave_") &&
         valid_hex(marker + 8, 32, 32) &&
         ((!g_strcmp0(kind, "open") && !g_strcmp0(psk, "")) ||
          (!g_strcmp0(kind, "wpa2") && valid_hex(psk, 64, 64)));
}

static char *add(Backend *b, const char *hex, const char *kind, const char *psk,
                 const char *marker, GError **error) {
  if (!valid_profile(hex, kind, psk, marker)) {
    fail(error, "Invalid profile.");
    return NULL;
  }
  g_autofree char *id = request(b, "ADD_NETWORK", error);
  if (!id)
    return NULL;
  if (!numeric(id)) {
    fail(error, "Invalid profile identifier.");
    return NULL;
  }
  if (command(b, error, "SET_NETWORK %s ssid %s", id, hex) &&
      command(b, error, "SET_NETWORK %s id_str \"%s\"", id, marker) &&
      command(b, error, "SET_NETWORK %s priority 10", id) &&
      command(b, error, "SET_NETWORK %s key_mgmt %s", id,
              !strcmp(kind, "open") ? "NONE" : "WPA-PSK") &&
      (!strcmp(kind, "open") ||
       (command(b, error, "SET_NETWORK %s proto RSN", id) &&
        command(b, error, "SET_NETWORK %s psk %s", id, psk))))
    return g_steal_pointer(&id);
  command(b, NULL, "REMOVE_NETWORK %s", id);
  return NULL;
}

gboolean restore(Backend *b, GError **error) {
  if (b->restored)
    return TRUE;
  g_autoptr(Json) store = load_store(b, error);
  if (!store)
    return FALSE;
  if (json_object_object_length(store)) {
    g_autoptr(Json) existing = profiles(b, error);
    if (!existing)
      return FALSE;
    json_object_object_foreach(store, identity, item) {
      // Older stores used the hex SSID alone as the key.
      g_auto(GStrv) parts = g_strsplit(identity, "/", 2);
      const char *hex = parts[0], *kind = string_field(item, "security");
      const char *marker = string_field(item, "marker"),
                 *psk = string_field(item, "psk");
      if (!valid_profile(hex, kind, psk, marker) ||
          (parts[1] && strcmp(parts[1], kind)))
        return fail(error, "Invalid saved profile.");
      gboolean found = FALSE;
      g_autofree char *quoted = g_strdup_printf("\"%s\"", marker);
      for (size_t i = 0; i < json_object_array_length(existing); i++) {
        Json *p = json_object_array_get_idx(existing, i);
        if (strcmp(hex, string_field(p, "ssid_hex")) ||
            strcmp(kind, string_field(p, "security")))
          continue;
        g_autofree char *cmd =
            g_strdup_printf("GET_NETWORK %s id_str", string_field(p, "id"));
        g_autofree char *reply = request(b, cmd, NULL);
        if (!g_strcmp0(quoted, reply))
          found = TRUE;
      }
      if (found)
        continue;
      g_autofree char *id = add(b, hex, kind, psk, marker, error);
      if (!id)
        return FALSE;
      if (!command(b, error, "ENABLE_NETWORK %s", id)) {
        command(b, NULL, "REMOVE_NETWORK %s", id);
        return FALSE;
      }
    }
  }
  b->restored = TRUE;
  return TRUE;
}

static gboolean save(Backend *b, const char *hex, const char *kind,
                     const char *psk, const char *marker, GError **error) {
  g_autoptr(Json) store = load_store(b, error);
  if (!store)
    return FALSE;
  Json *profile = json_object_new_object();
  put_string(profile, "security", kind);
  put_string(profile, "psk", psk);
  put_string(profile, "marker", marker);
  g_autofree char *identity = g_strconcat(hex, "/", kind, NULL);
  json_object_object_add(store, identity, profile);
  Json *legacy = field(store, hex);
  if (legacy && !g_strcmp0(string_field(legacy, "security"), kind))
    json_object_object_del(store, hex);
  return g_file_set_contents_full(
             b->store, json_object_to_json_string(store), -1,
             G_FILE_SET_CONTENTS_CONSISTENT | G_FILE_SET_CONTENTS_DURABLE, 0600,
             NULL) ||
         fail(error, "Cannot save private profile.");
}

Json *join_network(Backend *b, const char *hex, const char *kind,
                   const char *password, gboolean remember, GError **error) {
  if (!valid_hex(hex, 2, 64) ||
      (strcmp(kind, "wpa2") && strcmp(kind, "open"))) {
    fail(error, "Unsupported network name or security.");
    return NULL;
  }
  char psk[65] = "";
  if (*password && (strcmp(kind, "wpa2") || strlen(password) < 8 ||
                    strlen(password) > 63 || !g_str_is_ascii(password))) {
    fail(error, "WPA2 requires an 8–63 character ASCII password.");
    return NULL;
  }
  g_autoptr(Json) view = snapshot(b, FALSE, error);
  if (!view)
    return NULL;
  Json *networks = field(view, "networks");
  gboolean visible = FALSE;
  for (size_t i = 0; i < json_object_array_length(networks); i++) {
    Json *n = json_object_array_get_idx(networks, i);
    if (!strcmp(hex, string_field(n, "ssid_hex")) &&
        !strcmp(kind, string_field(n, "security")))
      visible = TRUE;
  }
  if (!visible) {
    fail(error, "Network is no longer available.");
    return NULL;
  }
  g_autoptr(Json) before = profiles(b, error);
  if (!before)
    return NULL;
  const char *id = NULL, *previous = NULL;
  for (size_t i = 0; i < json_object_array_length(before); i++) {
    Json *p = json_object_array_get_idx(before, i);
    if (bool_field(p, "current"))
      previous = string_field(p, "id");
    if (!id && !strcmp(hex, string_field(p, "ssid_hex")) &&
        !strcmp(kind, string_field(p, "security")))
      id = string_field(p, "id");
  }
  if (!strcmp(kind, "wpa2") && !id && !*password) {
    fail(error, "Enter the network password.");
    return NULL;
  }
  g_autofree char *created = NULL;
  char marker[41] = "airwave_";
  if (!id || *password) {
    guint8 random[16];
    arc4random_buf(random, sizeof random);
    for (size_t i = 0; i < sizeof random; i++)
      g_snprintf(marker + 8 + 2 * i, 3, "%02x", random[i]);
    if (*password) {
      guint8 salt[32], key[32];
      size_t len = strlen(hex) / 2;
      for (size_t i = 0; i < len; i++)
        salt[i] = 16 * g_ascii_xdigit_value(hex[2 * i]) +
                  g_ascii_xdigit_value(hex[2 * i + 1]);
      if (PKCS5_PBKDF2_HMAC_SHA1(password, strlen(password), salt, len, 4096,
                                 sizeof key, key) != 1) {
        fail(error, "Password derivation failed.");
        return NULL;
      }
      for (size_t i = 0; i < sizeof key; i++)
        g_snprintf(psk + 2 * i, 3, "%02x", key[i]);
      explicit_bzero(key, sizeof key);
    }
    created = add(b, hex, kind, psk, marker, error);
    if (!created) {
      explicit_bzero(psk, sizeof psk);
      return NULL;
    }
    id = created;
  }
  if (!command(b, error, "SELECT_NETWORK %s", id))
    goto rollback;
  gint64 deadline = g_get_monotonic_time() + 45 * G_USEC_PER_SEC;
  while (g_get_monotonic_time() < deadline) {
    g_autofree char *status = request(b, "STATUS", error);
    if (!status)
      goto rollback;
    g_autofree char *state = value(status, "wpa_state="),
                    *selected = value(status, "id=");
    if (!strcmp(state, "COMPLETED") && !strcmp(selected, id)) {
      for (size_t i = 0; i < json_object_array_length(before); i++) {
        Json *p = json_object_array_get_idx(before, i);
        if (!bool_field(p, "disabled") && strcmp(id, string_field(p, "id")) &&
            !command(b, error, "ENABLE_NETWORK %s", string_field(p, "id")))
          goto rollback;
      }
      if (created && remember && !save(b, hex, kind, psk, marker, error))
        goto rollback;
      explicit_bzero(psk, sizeof psk);
      Json *result = json_object_new_object();
      put_bool(result, "connected", TRUE);
      put_bool(result, "remembered", created && remember);
      put_string(result, "message",
                 "Associated. FreeBSD manages IP configuration.");
      return result;
    }
    g_usleep(G_USEC_PER_SEC);
  }
  fail(error, "Association timed out. Recovery requested.");
rollback:
  explicit_bzero(psk, sizeof psk);
  if (created)
    command(b, NULL, "REMOVE_NETWORK %s", created);
  if (previous)
    command(b, NULL, "SELECT_NETWORK %s", previous);
  for (size_t i = 0; i < json_object_array_length(before); i++) {
    Json *p = json_object_array_get_idx(before, i);
    command(b, NULL, "%s_NETWORK %s",
            bool_field(p, "disabled") ? "DISABLE" : "ENABLE",
            string_field(p, "id"));
  }
  return NULL;
}
