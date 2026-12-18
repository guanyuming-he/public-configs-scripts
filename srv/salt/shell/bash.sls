# The bash.sls installs bash packages and configures bash.
# On Windows the same files are used by Git Bash.

{% from "map.jinja" import user, home, is_windows %}
{% from "map.jinja" import install_pkgs %}

{# Windows has no POSIX owner or mode. Source files are copied without
   templating, so Salt does not convert their line endings. #}
{% macro owner(mode) %}
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
    - mode: '{{ mode }}'
{%- endif %}
{%- endmacro %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('bash_pkg', 'shell_bash') }}

bash_rc:
  file.managed:
    - name: {{ (home ~ '/.bashrc') | json }}
    - source: salt://shell/files/.bashrc
{{- owner('0600') }}

bash_aliases:
  file.managed:
    - name: {{ (home ~ '/.bash_aliases') | json }}
    - source: salt://shell/files/.bash_aliases
{{- owner('0600') }}

bash_rc_dir:
  file.recurse:
    - name: {{ (home ~ '/.bashrc.d') | json }}
    - source: salt://shell/files/.bashrc.d
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
    - dir_mode: 700
    - file_mode: 600
{%- endif %}
    - makedirs: True
    - clean: False

{% if is_windows %}
# Git Bash starts login shells, which do not read .bashrc by themselves.
# An existing .bash_profile is left alone.
bash_profile:
  file.managed:
    - name: {{ (home ~ '/.bash_profile') | json }}
    - source: salt://shell/files/.bash_profile
    - replace: False
{% endif %}
