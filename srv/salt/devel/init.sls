{% from 'map.jinja' import is_windows, lists %}
{% from 'devel/map.jinja' import unsupported_on_windows %}
{% set roles = lists['devel'] %}

include:
  - devel.pkgs
  - devel.git

{% if 'python' in roles %}
  - devel.python
{% endif %}

{% if not is_windows %}
{% for role in roles %}
{% if role in unsupported_on_windows %}
  - devel.{{role}}
{% endif %}
{% endfor %}
{% endif %}

{# These are not ported to Windows yet. #}
{% set unported = [] %}
{% if is_windows %}
{% for role in unsupported_on_windows %}
{% if role in roles %}{% do unported.append(role) %}{% endif %}
{% endfor %}
{% endif %}
{% if unported %}
devel_unported_roles:
  test.show_notification:
    - text: {{ ('Skipped on Windows (not ported yet): ' ~ unported | join(', ')) | json }}
{% endif %}
