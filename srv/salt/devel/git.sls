# The git.sls installs git and configures it.

{% from "map.jinja" import user, home %}
{% from "map.jinja" import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('devel_git_pkgs', 'devel_git') }}

{% if not is_windows %}

#git_config:
#  file.managed:
#    - name: {{home}}/.gitconfig
#    - source: salt://devel/files/git/.gitconfig
#    - user: {{user}}
#    - group: {{user}}
#    - mode: 600

git_ignore:
  file.managed:
    - name: {{home}}/.config/git/ignore
    - source: salt://devel/files/git/.gitignore
    - user: {{user}}
    - group: {{user}}
    - mode: 600
    - makedirs: True

{{home}}/Documents/git_repos:
  file.directory:
    - user: {{user}}
    - group: {{user}}
    - mode: 755
    - makedirs: True
{% endif %}
