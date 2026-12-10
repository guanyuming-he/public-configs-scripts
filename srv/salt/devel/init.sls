{% set roles = grains.get('devel', []) %}

include:
  - devel.pkgs
  - devel.git

{% if 'texlive' in roles %}
  - devel.texlive
{% endif %}
{% if 'spack' in roles %}
  - devel.spack
{% endif %}
