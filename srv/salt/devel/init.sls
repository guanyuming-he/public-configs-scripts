{% from 'map.jinja' import is_windows %}
{% set roles = grains.get('devel', []) %}

{% set unsup_win = ['texlive', 'spack'] %}

include:
  - devel.pkgs
  - devel.git

{% if 'python' in roles %}
  - devel.python
{% endif %}

{% if not is_windows %}
{% for role in roles %}
{% if role in unsup_win %}
  - devel.{{role}}
{% endif %}
{% endfor %}
{% endif %}

{# These are not ported to Windows yet. #}
{% set unported = [] %}
{% if is_windows %}
{% for role in unsup_win %}
{% if role in roles %}{% do unported.append(role) %}{% endif %}
{% endfor %}
{% endif %}
{% if unported %}
devel_unported_roles:
  test.show_notification:
    - text: {{ ('Skipped on Windows (not ported yet): ' ~ unported | join(', ')) | json }}
{% endif %}
