PORTNAME= freebsd-airwave
DISTVERSION= 0.1.0.a3
CATEGORIES= net-mgmt gnome
# Development overlay: make -C ports/net-mgmt/freebsd-airwave WRKSRC=/path/to/checkout NO_CHECKSUM=yes
DISTFILES=
MAINTAINER= denis@lemire.name
COMMENT= Native FreeBSD Wi-Fi in GNOME Quick Settings
WWW= https://github.com/denislemire/freebsd-airwave
LICENSE= BSD2CLAUSE
LICENSE_FILE= ${WRKSRC}/LICENSE
RUN_DEPENDS= ${PYTHON_PKGNAMEPREFIX}pygobject>0:devel/py-pygobject \
	gnome-shell>0:x11/gnome-shell \
	libadwaita>0:x11-toolkits/libadwaita \
	polkit>0:sysutils/polkit
USES= python:3.12
NO_BUILD= yes
NO_ARCH= yes
NO_WRKSUBDIR= yes

do-install:
	cd ${WRKSRC} && ${SETENV} DESTDIR=${STAGEDIR} PREFIX=${PREFIX} PYTHON=${PYTHON_CMD} \
		${PYTHON_CMD} tools/install.py --plist > ${TMPPLIST}

.include <bsd.port.mk>
