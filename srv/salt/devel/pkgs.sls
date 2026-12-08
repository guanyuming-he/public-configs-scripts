{% from 'map.jinja' import pkgs %}
{% set roles = grains.get('devel', []) %}
{% set categories = grains.get('devel_categories', []) %}

{% for category in categories %}
devel_cat_{{ category }}_pkgs:
  pkg.installed:
    - pkgs: {{ pkgs['devel_' ~ category] | json }}
{% endfor %}

# Install git if grains have at least one devel role
{% if roles %}
devel_git_pkgs:
  pkg.installed:
    - pkgs: {{ pkgs['devel_git'] | json }}
{% endif %}

{% for role in ['c++', 'fortran', 'python', 'go', 'java', 'rust'] %}
{% if role in roles  %}
devel_role_{{ role }}_pkgs:
  pkg.installed:
    - pkgs: {{ pkgs['devel_' ~ role] | json }}
{% endfor %}
