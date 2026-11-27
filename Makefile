# SPDX-License-Identifier: BSD-2-Clause
# Keep relative source, test and staging paths valid inside a FreeBSD src tree.
.OBJDIR: ${.CURDIR}
PREFIX?=/usr/local
PYTHON?=python3.12
BUILD?=work
DEBUGFLAGS?=-g -O0 -fno-omit-frame-pointer
COMMON=-std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-deprecated-declarations -fstack-protector-strong
all: $(BUILD)/airwave $(BUILD)/airwaved

$(BUILD)/airwave: src/app.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -o $@ src/app.c $$(pkg-config --cflags --libs libadwaita-1 json-c) $(LDFLAGS)

$(BUILD)/airwaved: src/backend.c src/service.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -o $@ src/service.c src/backend.c $$(pkg-config --cflags --libs gio-2.0 json-c) -lcrypto $(LDFLAGS)

$(BUILD)/test-ui: tests/ui.c src/app.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -o $@ tests/ui.c $$(pkg-config --cflags --libs libadwaita-1 json-c) $(LDFLAGS)

test: all $(BUILD)/test-ui
	dbus-run-session -- $(PYTHON) tests/native.py

install: all
	PREFIX=$(PREFIX) BUILD=$(BUILD) $(PYTHON) tools/install.py

.PHONY: all test install
