# For C/C++ devel
{% from 'map.jinja' import pkgs %}

# Since most are covered in devel_basic.sls
# here I just include auxiliary packages, e.g., for LSP.
cpp_pkgs:
  pkg.installed:
    - pkgs:
      - {{ pkgs['devel_cpp'] }}
