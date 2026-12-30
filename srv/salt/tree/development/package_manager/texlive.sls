{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# This installs TeXLive using the installer.

{% from "map.jinja" import user, home %}

# gpg: the public key for TeXLive. the texlive node: curl and perl.
include:
  - install
  - tree.essential.gnupg

tl_working_dir:
  file.recurse:
    - name: {{home}}/.salt_working/texlive
    - source: salt://tree/development/package_manager/files/texlive
    - user: {{user}}
    - group: {{user}}
    - dir_mode: 700
    - makedirs: True

install_tl:
 cmd.script:
  - source: salt://tree/development/package_manager/files/install-texlive.bash
  - cwd: {{home}}/.salt_working/texlive
  - runas: {{user}}
  - shell: bash
  # Skip if installed under ~/texlive, or tlmgr exists elsewhere.
  - unless: >-
      ls {{home}}/texlive/20*/bin/*/tlmgr >/dev/null 2>&1 ||
      su -l {{user}} -c "command -v tlmgr >/dev/null 2>&1"
  - require:
    - file: tl_working_dir
    - development_package_manager_pkgs
    - sls: tree.essential.gnupg

{% endif %}
