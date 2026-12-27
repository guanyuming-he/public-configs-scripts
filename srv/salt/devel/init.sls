# Configuration of the development tools. Their packages are in
# devel/languages/, devel/pkg_mgrs/ and devel/categories/, selected by the
# devel.* grains (see packages/init.sls).

{% from 'map.jinja' import is_windows, lists %}
{% from 'devel/map.jinja' import pkg_mgr_configs %}
{% set configured = pkg_mgr_configs | select('in', lists['devel.pkg_mgrs']) | list %}

include:
  - devel.git
{% if 'python' in lists['devel.languages'] %}
  - devel.python
{% endif %}
{% if not is_windows %}
{% for pkg_mgr in configured %}
  - devel.{{ pkg_mgr }}
{% endfor %}
{% for category in ['debug', 'profile'] if category in lists['devel.categories'] %}
  - devel.{{ category }}
{% endfor %}
{% endif %}

{% if is_windows and configured %}
devel_unported_pkg_mgrs:
  test.show_notification:
    - text: {{ ('Skipped on Windows (not ported yet): ' ~ configured | join(', ')) | json }}
{% endif %}
