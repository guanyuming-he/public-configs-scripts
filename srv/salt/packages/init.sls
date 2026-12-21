# Every package state, so that all packages are in place before any state
# that configures them runs: the fixed ones, then the ones the grains select
# (selected_states in map.jinja: devel.languages, utility, editor, ...).

{% from 'map.jinja' import is_windows, desktop, lists, selected_states %}

include:
  - packages.essential
{% if lists['packages.extra'] %}
  - packages.extra
{% endif %}
  - packages.git
{% if not is_windows %}
  - packages.bash
  - packages.gpg
{% endif %}
{% if desktop != '' %}
  - packages.desktop
{% endif %}
{% for state in selected_states %}
  - {{ state }}
{% endfor %}
