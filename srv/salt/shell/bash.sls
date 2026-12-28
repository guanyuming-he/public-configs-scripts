# The bash.sls configures bash; its package declaration lives in shell/pkgs/bash.sls.
# On Windows the same files are used by Git Bash.

{% from "map.jinja" import user, home, is_windows %}

{% if not is_windows %}
include:
  - shell.pkgs.bash
{% endif %}

{# Windows has no POSIX owner or mode. Source files are copied without
   templating, so Salt does not convert their line endings. #}
{% macro owner(mode) %}
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
    - mode: '{{ mode }}'
{%- endif %}
{%- endmacro %}


bash_rc:
  file.managed:
{% if not is_windows %}
    - require:
      - sls: shell.pkgs.bash
{% endif %}
    - name: {{ (home ~ '/.bashrc') | json }}
    - source: salt://shell/files/.bashrc
{{- owner('0600') }}

bash_aliases:
  file.managed:
{% if not is_windows %}
    - require:
      - sls: shell.pkgs.bash
{% endif %}
    - name: {{ (home ~ '/.bash_aliases') | json }}
    - source: salt://shell/files/.bash_aliases
{{- owner('0600') }}

bash_rc_dir:
  file.recurse:
{% if not is_windows %}
    - require:
      - sls: shell.pkgs.bash
{% endif %}
    - name: {{ (home ~ '/.bashrc.d') | json }}
    - source: salt://shell/files/.bashrc.d
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
    - dir_mode: '0700'
    - file_mode: '0600'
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

{% if not is_windows %}
# For the `make-doc` alias in .bash_aliases.
doc_makefile:
  file.managed:
    - name: /usr/share/doc/Makefile
    - source: salt://shell/files/doc.mk
    - user: root
    - group: root
    - mode: '0644'
    - require:
      - sls: shell.pkgs.bash
{% endif %}
