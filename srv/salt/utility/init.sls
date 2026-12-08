{% set selected = grains.get('utility', []) %}

{% if selected %}
include:
  - utility.pkgs
{% endif %}
