# Configuration of the development tools. Their packages are in
# devel/languages/, devel/roles/ and devel/categories/, selected by the
# devel.* grains (see packages/init.sls).

{% from 'map.jinja' import is_windows, lists %}
{% from 'devel/map.jinja' import role_configs %}
{% set configured = role_configs | select('in', lists['devel.roles']) | list %}

include:
  - devel.git
{% if 'python' in lists['devel.languages'] %}
  - devel.python
{% endif %}
{% if not is_windows %}
{% for role in configured %}
  - devel.{{ role }}
{% endfor %}
{% for category in ['debug', 'profile'] if category in lists['devel.categories'] %}
  - devel.{{ category }}
{% endfor %}
{% endif %}

{% if is_windows and configured %}
devel_unported_roles:
  test.show_notification:
    - text: {{ ('Skipped on Windows (not ported yet): ' ~ configured | join(', ')) | json }}
{% endif %}
