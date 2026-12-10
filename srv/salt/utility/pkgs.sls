{% from 'map.jinja' import pkgs %}

{% for category in grains.get('utility', []) %}
utility_{{ category }}:
  pkg.installed:
    - pkgs: {{ pkgs['utility_' ~ category] | json }}
{% endfor %}
