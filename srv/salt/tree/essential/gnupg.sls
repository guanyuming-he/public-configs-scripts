{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
{% from "map.jinja" import user, home %}

include:
  - install

gpg_dir:
  file.recurse:
    - name: {{home}}/.gnupg
    - source: salt://tree/essential/files/gpg/.gnupg
    - user: {{user}}
    - group: {{user}}
    - file_mode: '0600'
    - dir_mode: '0700'
    - makedirs: True
    # Makes salt merge instead of replacing the target dir.
    - clean: False

gpg_key_files:
  file.recurse:
    - name: {{home}}/.salt_working/gpg/public
    - source: salt://tree/essential/files/gpg/public
    - user: {{user}}
    - group: {{user}}
    - file_mode: '0600'
    - dir_mode: '0700'
    - makedirs: True

# import whenever pubkey changes.
gpg_import_public_keys:
  cmd.run:
    - name: |
        find {{home}}/.salt_working/gpg/public -type f -name '*.gpg' -print0 \
          | xargs -0 -r gpg --import
    - runas: {{user}}
    - env:
        - GNUPGHOME: {{home}}/.gnupg
    - onchanges:
      - file: gpg_key_files
    - require:
      - essential_pkgs

{% endif %}
