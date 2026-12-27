# SPDX-License-Identifier: BSD-2-Clause
"""Check compiled catalogs and a staged installation. No display or bus needed."""
import gettext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

DOMAIN = 'freebsd-airwave'
XML_LANG = '{http://www.w3.org/XML/1998/namespace}lang'
build = Path(os.environ.get('BUILD', 'work'))


def translate(language, text):
    return gettext.translation(DOMAIN, build/'locale', [language]).gettext(text)


# One string from each source: application, extension and both daemon error paths.
assert translate('pt_BR', 'Nearby networks') == 'Redes próximas'
assert translate('pt_BR', 'All networks…') == 'Todas as redes…'
assert translate('pt_BR', 'Enter the network password.') == 'Digite a senha da rede.'
assert translate('pt_BR', 'Wi-Fi access was not authorized.') == 'O acesso ao Wi-Fi não foi autorizado.'
assert json.load(open('extension/metadata.json'))['gettext-domain'] == DOMAIN

with tempfile.TemporaryDirectory(prefix='airwave-stage-') as stage:
    env = {**os.environ, 'DESTDIR': stage, 'PREFIX': '/usr/local', 'BUILD': str(build)}
    plist = subprocess.check_output([sys.executable, 'tools/install.py', '--plist'],
                                    env=env, text=True).splitlines()
    share = Path(stage)/'usr/local/share'
    for language in Path('po/LINGUAS').read_text().split():
        catalog = f'locale/{language}/LC_MESSAGES/{DOMAIN}.mo'
        assert (share/catalog).is_file(), catalog
        assert 'share/' + catalog in plist, catalog
    desktop = (share/'applications/org.freebsd.Airwave.desktop').read_text().splitlines()
    assert 'Comment=Find your next connection' in desktop
    assert 'Comment[pt_BR]=Encontre sua próxima conexão' in desktop
    policy = ET.parse(share/'polkit-1/actions/org.freebsd.airwave.policy')
    for action in policy.iter('action'):
        for tag in ['description', 'message']:
            assert [node.get(XML_LANG) for node in action.iter(tag)] == [None, 'pt_BR'], action.get('id')
print('Translation catalogs and staged installation passed.')
