PORTNAME= freebsd-airwave
DISTVERSION= 0.1.0.a4
CATEGORIES= net-mgmt gnome
DISTFILES=
MAINTAINER= denis@lemire.name
COMMENT= Native FreeBSD Wi-Fi in GNOME Quick Settings
WWW= https://github.com/denislemire/freebsd-airwave
LICENSE= BSD2CLAUSE
LICENSE_FILE= ${WRKSRC}/LICENSE
LIB_DEPENDS= libadwaita-1.so:x11-toolkits/libadwaita \
	libjson-c.so:devel/json-c
BUILD_DEPENDS= polkit>0:sysutils/polkit
RUN_DEPENDS= gnome-shell>0:x11/gnome-shell polkit>0:sysutils/polkit
USES= gettext gnome pkgconfig python:3.12,build ssl
USE_GNOME= glib20 gtk40
NO_WRKSUBDIR= yes
ALL_TARGET= all

do-install:
	cd ${WRKSRC} && ${SETENV} DESTDIR=${STAGEDIR} PREFIX=${PREFIX} \
		${PYTHON_CMD} tools/install.py --plist > ${TMPPLIST}

.include <bsd.port.mk>
