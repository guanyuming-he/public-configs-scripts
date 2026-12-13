{% from 'map.jinja' import is_windows %}
{% set roles = grains.get('devel', []) %}

include:
  - devel.pkgs
  - devel.git

{% if not is_windows %}
{% if 'texlive' in roles %}
  - devel.texlive
{% endif %}
{% if 'spack' in roles %}
  - devel.spack
{% endif %}
{% endif %}

{# texlive and spack are not ported to Windows yet. #}
{% set unported = [] %}
{% if is_windows %}
{% for role in ['texlive', 'spack'] %}
{% if role in roles %}{% do unported.append(role) %}{% endif %}
{% endfor %}
{% endif %}
{% if unported %}
devel_unported_roles:
  test.show_notification:
    - text: {{ ('Skipped on Windows (not ported yet): ' ~ unported | join(', ')) | json }}
{% endif %}
