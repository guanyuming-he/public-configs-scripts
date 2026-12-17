{% from 'map.jinja' import lists %}
{% set editors = ['vim', 'nvim', 'emacs'] | select('in', lists['editor']) | list %}

{% if editors %}
include:
{% for editor in editors %}
  - edit.{{ editor }}
{% endfor %}
{% endif %}
