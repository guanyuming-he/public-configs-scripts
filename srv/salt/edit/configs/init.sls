# Configuration states mirror the selected package states in edit/pkgs/.

{% from 'map.jinja' import lists, groups %}
{% set editors = lists['edit.pkgs'] | select('in', groups['edit.pkgs']) | list %}

{% if editors %}
include:
{% for editor in editors %}
  - edit.configs.{{ editor }}
{% endfor %}
{% endif %}
