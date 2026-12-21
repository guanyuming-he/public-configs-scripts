# Configures the editors of the `editor` grain: edit/<editor>.sls for each.
# Their packages are in editor/.

{% from 'map.jinja' import lists, groups %}
{% set editors = lists['editor'] | select('in', groups['editor']) | list %}

{% if editors %}
include:
{% for editor in editors %}
  - edit.{{ editor }}
{% endfor %}
{% endif %}
