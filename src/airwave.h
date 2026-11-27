// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <gio/gio.h>
#include <json-c/json.h>
#include <unistd.h>
#define BUS "org.freebsd.Airwave1"
#define PATH "/org/freebsd/Airwave1"
typedef struct json_object Json;
G_DEFINE_AUTOPTR_CLEANUP_FUNC(Json, json_object_put)
#define field json_object_object_get
#define string_field(o, k) json_object_get_string(field(o, k))
#define bool_field(o, k) json_object_get_boolean(field(o, k))
#define int_field(o, k) json_object_get_int(field(o, k))
#define put_string(o, k, v)                                                    \
  json_object_object_add(o, k, json_object_new_string(v))
#define put_bool(o, k, v)                                                      \
  json_object_object_add(o, k, json_object_new_boolean(v))
#define put_int(o, k, v) json_object_object_add(o, k, json_object_new_int(v))
typedef struct {
  const char *interface, *socket_dir, *store;
  gboolean restored;
} Backend;
Json *snapshot(Backend *, gboolean, GError **);
Json *join_network(Backend *, const char *, const char *, const char *,
                   gboolean, GError **);
gboolean restore(Backend *, GError **);
gboolean valid_hex(const char *, size_t, size_t);
