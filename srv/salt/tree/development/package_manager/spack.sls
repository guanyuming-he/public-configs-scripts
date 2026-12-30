{% from 'map.jinja' import user, home, is_windows %}

{% if not is_windows %}

include:
  - install
  - tree.essential.git

spack:
  git.latest:
    - name: https://github.com/spack/spack
    - target: {{home}}/Documents/git_repos/spack
    - user: {{user}}
    - rev: v1.2.3
    - require:
      - development_package_manager_pkgs
      - sls: tree.essential.git

spack_files:
  file.recurse:
    - name: {{home}}/.spack
    - source: salt://tree/development/package_manager/files/spack
    - user: {{user}}
    - group: {{user}}
    - dir_mode: 755
    - file_mode: 644
    - makedirs: True

{% endif %}
