# This installs TeXLive using the installer.

{% from "map.jinja" import user, home %}

# gpg: the public key for TeXLive. devel.roles.texlive: curl and perl.
include:
  - devel.roles.texlive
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
  - creates: {{home}}/texlive
  # Unless tlmgr exists.
  - unless: 'su -l {{user}} -c "command -v tlmgr >/dev/null 2>&1"'
  - require:
    - file: tl_working_dir
    - sls: devel.roles.texlive
    - sls: utility.gpg
