# SPDX-License-Identifier: BSD-2-Clause
# Keep relative source, test and staging paths valid inside a FreeBSD src tree.
.OBJDIR: ${.CURDIR}
PREFIX?=/usr/local
PYTHON?=python3.12
BUILD?=work
DOMAIN=freebsd-airwave
LINGUAS!=cat po/LINGUAS
DEBUGFLAGS?=-g -O0 -fno-omit-frame-pointer
COMMON=-std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-deprecated-declarations -fstack-protector-strong
DESKTOP=org.freebsd.Airwave.desktop
POLICY=org.freebsd.airwave.policy
SOURCES=src/app.c src/service.c src/backend.c extension/extension.js share/$(DESKTOP) share/$(POLICY)
CATALOGS=$(LINGUAS:@l@$(BUILD)/locale/$l/LC_MESSAGES/$(DOMAIN).mo@)
all: $(BUILD)/airwave $(BUILD)/airwaved $(CATALOGS) $(BUILD)/$(DESKTOP) $(BUILD)/$(POLICY)

$(BUILD)/airwave: src/app.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -DLOCALEDIR='"$(PREFIX)/share/locale"' -o $@ src/app.c $$(pkg-config --cflags --libs libadwaita-1 json-c) $(LDFLAGS)

$(BUILD)/airwaved: src/backend.c src/service.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -o $@ src/service.c src/backend.c $$(pkg-config --cflags --libs gio-2.0 json-c) -lcrypto $(LDFLAGS)

$(BUILD)/test-ui: tests/ui.c src/app.c src/airwave.h
	mkdir -p $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(COMMON) $(DEBUGFLAGS) -DLOCALEDIR='"$(BUILD:tA)/locale"' -o $@ tests/ui.c $$(pkg-config --cflags --libs libadwaita-1 json-c) $(LDFLAGS)

.for l in $(LINGUAS)
$(BUILD)/locale/$l/LC_MESSAGES/$(DOMAIN).mo: po/$l.po
	mkdir -p $(@D)
	msgfmt --check --statistics -o $@ po/$l.po
.endfor

$(BUILD)/$(DESKTOP): share/$(DESKTOP) po/LINGUAS $(LINGUAS:%=po/%.po)
	mkdir -p $(BUILD)
	msgfmt --desktop --template=share/$(DESKTOP) -d po -o $@

# Polkit matches locale names such as pt_BR, but gettext 0.23 and later write pt-BR.
$(BUILD)/$(POLICY): share/$(POLICY) po/LINGUAS $(LINGUAS:%=po/%.po)
	mkdir -p $(BUILD)
	msgfmt --xml --template=share/$(POLICY) -d po -o $@.tmp
	sed -E 's/(xml:lang="[a-z]+)-([A-Z]+")/\1_\2/' $@.tmp > $@
	rm -f $@.tmp

# Daemon errors are plain English on the bus and translated by the application.
update-po:
	mkdir -p $(BUILD)
	xgettext --from-code=UTF-8 --add-location=file --add-comments=Translators: --package-name=$(DOMAIN) \
		--msgid-bugs-address=https://github.com/denislemire/freebsd-airwave/issues \
		--keyword=_ --keyword=fail:2 --keyword=g_dbus_method_invocation_return_dbus_error:3 \
		-o $(BUILD)/$(DOMAIN).pot $(SOURCES)
.for l in $(LINGUAS)
	msgmerge --quiet --update --backup=none --add-location=file po/$l.po $(BUILD)/$(DOMAIN).pot
.endfor

test: all $(BUILD)/test-ui
	dbus-run-session -- $(PYTHON) tests/native.py
	BUILD=$(BUILD) $(PYTHON) tests/i18n.py

install: all
	PREFIX=$(PREFIX) BUILD=$(BUILD) $(PYTHON) tools/install.py

.PHONY: all test install update-po
