# Direct SLS children of languages/, roles/, and categories/ are grain values.
{% from 'map.jinja' import lists, is_windows %}
{% from 'devel/map.jinja' import unsupported_on_windows %}

{% set selected = [] %}
{% for value in lists['devel_languages'] %}{% do selected.append('devel.languages.' ~ value) %}{% endfor %}
{% for value in lists['devel_roles'] if not (is_windows and value in unsupported_on_windows) %}{% do selected.append('devel.roles.' ~ value) %}{% endfor %}
{% for value in lists['devel_categories'] %}{% do selected.append('devel.categories.' ~ value) %}{% endfor %}

{% if selected %}
include:
{% for state in selected %}
  - {{ state }}
{% endfor %}
{% endif %}
