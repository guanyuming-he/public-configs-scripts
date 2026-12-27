# This installs TeXLive using the installer.

{% from "map.jinja" import user, home %}

# gpg: the public key for TeXLive. devel.pkg_mgrs.texlive: curl and perl.
include:
  - devel.pkg_mgrs.texlive
  - utility.gpg

tl_working_dir:
  file.recurse:
    - name: {{home}}/.salt_working/texlive
    - source: salt://devel/files/texlive
    - user: {{user}}
    - group: {{user}}
    - dir_mode: 700
    - makedirs: True

install_tl:
 cmd.script:
  - source: salt://devel/files/scripts/install-texlive.bash
  - cwd: {{home}}/.salt_working/texlive
  - runas: {{user}}
  - shell: bash
  # Skip if installed under ~/texlive, or tlmgr exists elsewhere.
  - unless: >-
      ls {{home}}/texlive/20*/bin/*/tlmgr >/dev/null 2>&1 ||
      su -l {{user}} -c "command -v tlmgr >/dev/null 2>&1"
  - require:
    - file: tl_working_dir
    - sls: devel.pkg_mgrs.texlive
    - sls: utility.gpg
