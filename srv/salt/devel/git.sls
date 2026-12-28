# The git.sls configures git; its package declaration lives in devel/pkgs/git.sls.
# Salt owns ~/.config/git/config and ~/.config/git/ignore. ~/.gitconfig is
# yours: it wins over Salt's file and receives `git config --global` changes.

{% from "map.jinja" import user, home, is_windows %}
{% from "devel/map.jinja" import git %}

include:
  - devel.pkgs.git

{# Windows has no POSIX owner or mode. #}
{% macro owner(mode) %}
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
    - mode: '{{ mode }}'
{%- endif %}
{%- endmacro %}


{# Built here and written with file.decode: templated files and `contents`
   get CRLF line endings on Windows, decoded bytes do not. #}
{% set lines = ['# Managed by Salt. Put your own settings in ~/.gitconfig.'] %}
{% for section, values in git.items() %}
{% do lines.append('[' ~ section ~ ']') %}
{% for key, value in values.items() %}
{% set text = value | string | lower if value is boolean else value | string %}
{% set escaped = text.replace('\\', '\\\\').replace('"', '\\"') %}
{% do lines.append('\t' ~ key ~ ' = "' ~ escaped ~ '"') %}
{% endfor %}
{% endfor %}
{% set content = lines | join('\n') ~ '\n' %}

git_config_dir:
  file.directory:
    - name: {{ (home ~ '/.config/git') | json }}
    - makedirs: True
    - require:
      - sls: devel.pkgs.git
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
{%- endif %}

git_config:
  file.decode:
    - name: {{ (home ~ '/.config/git/config') | json }}
    - encoding_type: base64
    - encoded_data: {{ content | base64_encode | json }}
    - require:
      - file: git_config_dir

{% if not is_windows %}
git_config_owner:
  file.managed:
    - name: {{ (home ~ '/.config/git/config') | json }}
    - replace: False
    - user: {{ user }}
    - group: {{ user }}
    - mode: '0600'
    - require:
      - file: git_config
{% endif %}

# Must exist, or `git config --global` writes into the file Salt owns.
git_config_personal:
  file.managed:
    - name: {{ (home ~ '/.gitconfig') | json }}
    - replace: False
    - require:
      - sls: devel.pkgs.git
{%- if not is_windows %}
    - user: {{ user }}
    - group: {{ user }}
{%- endif %}

git_ignore:
  file.managed:
    - name: {{ (home ~ '/.config/git/ignore') | json }}
    - source: salt://devel/files/git/.gitignore
{{- owner('0600') }}
    - require:
      - file: git_config_dir

{% if not is_windows %}
git_repos_dir:
  file.directory:
    - name: {{ (home ~ '/Documents/git_repos') | json }}
    - require:
      - sls: devel.pkgs.git
    - user: {{ user }}
    - group: {{ user }}
    - mode: '0755'
    - makedirs: True
{% endif %}
