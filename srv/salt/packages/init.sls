# Collect package states in one phase: the fixed ones, then the ones selected
# by the grains (selected_states in map.jinja). Include order is not a
# dependency; configuration states must require the package SLSs they need.

{% from 'map.jinja' import is_windows, desktop, lists, selected_states %}

include:
  - packages.essential
{% if lists['packages.extra'] %}
  - packages.extra
{% endif %}
  - devel.pkgs.git
{% if not is_windows %}
  - shell.pkgs.bash
  - utility.gpg.pkgs
{% endif %}
{% if desktop != '' %}
  - desktop.pkgs.basic
{% endif %}
{% for state in selected_states %}
  - {{ state }}
{% endfor %}
