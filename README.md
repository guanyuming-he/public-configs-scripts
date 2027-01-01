The part of my configs and scripts which does not expose private information
about me is better left public, for two reasons. 
1. They can help others 
2. I can access them without logging to my github, in public working computers. 

# How to use
Since Salt has root/admin privilege on your system and touches many things, it's 
*ESSENTIAL* to make sure the files do what you want to your system; you should
generally skim through them, and make sure they aren't altered during and after
downloading from my repo. In particular, if you downloaded the files as a
normal user, then your system is as secure as that user if you decide to use
Salt with these files.

## Prerequisites
Please install Salt and Python, with jsonschema, PyYAML and pytest in
Python. Windows needs Salt 3007.1 or newer, and an elevated shell.

## Deploy salt files
You could either manually do this or use my ./scripts/deploy-salt-files.bash,
which replaces /srv/salt.
Again, your system is as secure as the user who can modify these files.

## OOBE script
First, cd scripts/oobe and invoke python(3) ./configure.py ask >./grains.json.
What can be installed is described by srv/salt/tree/: each folder is a node
whose node.yaml lists the available packages and defaults;
srv/salt/package_map.json maps logical package names to OS packages. 
Picks are grains named after the top-level category (for example `desktop` or
`development`), with nested objects selecting subcategories. The
`essential` category is always applied and is displayed by the wizard but is
not a user choice. Wherever your answers equal a category's defaults, the
grains say `{}`, so they follow later changes to those defaults.

The script will ask you a bunch of questions and generate a file that describes
your system config in Salt grains. Answers use the following syntax:

- Boolean: `y`/`yes` or `n`/`no`.
- Choice: one displayed choice number.
- Multiple choice: displayed choice numbers separated by commas or spaces;
  `[]` selects nothing.
- String and user: enter the text directly.
- String list: enter comma-separated values; `[]` supplies an empty list.

For every question, pressing Enter uses its default, if one is defined;
otherwise it omits an optional value. Entering `none` omits an optional value
instead of using its default. `none` is not accepted for required questions.
The literal `[]` is only valid for multiple-choice and string-list questions.
For string lists, commas separate items and cannot be included inside an item.

Then, you generally should inspect the grains.json, before installing it as
/etc/salt/minion.d/grains.conf, either manually or via sudo ./apply.py <
grains.json (Linux only). apply.py also invokes salt for you; try --dry-run
first.

## Invoking salt
If you installed it manually, run salt-call --local state.apply. This should
setup your system in the background and generally should not fail.


# Principles
I manage my systems with several principles
1. Data-driven: system configurations are defined by descriptive data, instead
   of imperative scripts or programs.
2. Encapsulation: I try to enforce an abstract interface between data and the
   back-end which implements the effect of the configurations. 
3. Flexibility: although the state-of-the-art, functional & content-addressable
   pkg managers like Nix and Spack could do many things well, they have
weaknesses for certain situations. In particular, 
    - their models are designed for mature and stable packages, instead of one
      which undergoes heavy and rapid prototyping.
    - their models require additional information for each package, which still
      isn't available for many packages
    - they do not currently integrate well with other pkg managers, such as
      opam, npm.
4. KISS: a plain description of the config that is natively supported by JSON
   is preferred over a new mechanism.
5. Cross-platform: the same data describes the union of all possible setups in
   all OSes I consider. What an OS can't do is skipped with a warning.

Before deploying changes, run ./scripts/check.bash (--all for every grain
choice).

Remote access software (SSH, VNC, ...) is for servers only, and skipped unless
you set the grain by hand:
salt-call --local grains.setval security '{allow_remote_access: true}'

# Architecture

## SaltStack for OS
The foundation of my system setup will be a core of stable packages and
configurations that comprise the OS environment. I use Salt(Stack) for this
task. Salt's architecture reflects my principles 1 and 2 well; and it is
flexible enough to allow OS-specific configurations. In fact, flexibility
should be the most important part here, since I plan my configurations to be
cross-platform; and some OSes simply are not so compatible with a more powerful
yet more strict model of software. 

The primary job of the Salt files is to install the necessary packages, based
on a descriptive grains file that describes the roles and top-level settings of
the system. I also write an OOBE script to automate the generation of the
grains file (in ./scripts/oobe/). Accompanying this is to install configuration
files of software packages; many major packages allow descriptive and
cross-platform configuration files.

Where the OS gets more complex and needs some dedicated scripts to configure, I
will write my own scripts following my principles, and Salt only invokes them.
An example is ./srv/salt/tree/desktop/files/configurator/, which configures the
desktop environment of an OS, including shortcuts and display related settings.

## Functional, content-addressable managers for exact environment control
One reason why such managers were designed was to allow easy management of a
vast number of different configurations of software packages. In particular, in
scientific computing, one package of a fixed version may need to be compiled
many times with different compilers, flags, linking libraries, for different
targets, for experiments.

I use the Spack package manager for this task. It allows me to create
reproducible environments exact enough and manages them easily with its
content addressable design. Compared with similar works like Nix, I find the
biggest advantage of Spack being its not needing a specific system structure
(e.g., /var/nix), and can thus by installed without root permission and in
anywhere of a file system. In fact, it's unclear to me why Nix chose to enforce
this file system path. Spack also simplifies the description of packages
compared with Nix: whereas in Nix it's a full blown functional description
file, Spack's spec language is simple without loss of much exactness.

Salt will install Spack for me and set up fixed configurations for it.
Everything else I do inside spack is beyond Salt's control.

## Other pkg managers
As I stated earlier, Spack does not work well when it needs to manage packages
indirectly via other pkg managers (e.g. it's a mess to install opam in Spack
and try to install opam packages as Spack package as well). There are many
reasons for this problem, but the most impactful one is the custom structures
that package managers enforce on one's system (e.g. ~/.local ~/.config ~/.opam)
which Spack is unaware of.

As such, just like Salt doesn't know what's going on inside Spack, Spack
should also not have control for what's going on inside a package manager.
Therefore, at this stage, I am more inclined to use Salt to install package
managers. It will be a good contribution to the literature if one could figure
out how to unit them together, but for now let it be.

# Implementation

## What Salt tries to enforce
I imagine the foundational setup for each system as the following:
 - A config (Salt grains file) describes various categories of software pkgs.
   Formally, it is a list of categories, or described as a JSON dict {
"cat_name" : { cat_values }, ... }
 - Each category includes a list of pkgs that share the same functionality.
 - Categories can be nested. For example, category desktop can include category
   browser, image viewer, etc.
 - Each leaf of a config is a concrete pkg name.
 - Categories can mix pkg_names and cateogires as children.

Formally,
```
config: catgory+
category: (category|pkg_name)+
pkg_name: <string>
```

I try to generalize the term "pkg": it includes all three situations:
1. pkgs supported by pkg.installed 
2. pkgs supported by pkg.installed and also need to be configured additionally
   via a .sls file. The .sls file will have its pkg_name, under the same dir as
node.yaml.
3. pkgs unsupported by pkg.installed: will not be in node.yaml but will have a
   pkg_name.sls.

## File structure
./srv/salt contains the salt config files (.sls, .jinja), as well as any file
to be deployed to the real system during salt invocations.
./srv/salt/package_map.json contains the package map that maps logical package
names to names for each OS. Currently, only Debian and Windows names are put.
`map.jinja` loads this data and implements the installation rules, whereas
`./srv/salt/tree` maintains the config tree structure described above.

The srv/salt/tree will arrange files that define all possible configs. Each
category directory has a node.yaml that describes all possible pkg_names it can
contain; its subdirectories that also have a node.yaml are possible child
categories. A category may also have a files/ subdirectory containing resources
deployed by its Salt states; files/ is not a category. A user's grains file
must conform to the srv/salt/tree.

By contrast, ./scripts contains scripts that are invoked before salt, to setup
salt or for other unrelated things. Anything that is deployed by salt lives in
./srv/salt.


## OOBE script
My formal model enables the OOBE script to generate questions automatically by
scanning ./srv/salt/tree. Each category directory is a choice of a category,
and each package name or .sls leaf is a choice that the user can make. The
category's files/ subdirectory contains resources, not category choices.

The tree is validated before the wizard uses it. node.yaml only accepts the
keys `pkgs`, `default`, `prompt` and `skip_if_command`. `pkgs` must be a list
of unique package names. `default` must be a list of immediate children, or a
map from OS family to such lists. `prompt` must be a non-empty string, and
`skip_if_command` maps package names in `pkgs` to non-empty commands.

The validator also checks category and package names, unknown keys, empty
categories, duplicate entries, and whether defaults refer to immediate
children. OS-specific defaults must use a known OS family. Each package in
`pkgs` must exist in at least one OS map, and a package cannot have the same
name as a child category in the same node. A package may also have a
same-named .sls file; this is how a package can have both a package
installation and extra configuration. The same package may appear in
multiple categories.

The package map is plain JSON, so both Python and Salt read the same data.
The OOBE validator checks its OS maps and package specifications too. A value
can be a package name, a list of package names/specifications, an object with
`name`, optional `version` and optional `opts`, or `null` for a package that
is deliberately unavailable. A missing entry is also unavailable. Salt
loads the file through cp.get_file_str and load_json; map.jinja still handles
the installation logic and package overrides.

These checks enforce the structure of the model, not every possible
combination of packages. For example, my tool does not try to detect if
pkg_name A conflicts with pkg_name B. It is still my responsibility to make
sure the available choices make sense together, and I do not guarantee that
every possible combination is tested. The user also has to be careful when
defining his own grains.

## Tests

Run ./scripts/check.bash before deploying changes. It runs the configurator
tests, the category-tree validation tests, the grain consistency check, and
then renders Salt states for the default and selected configurations. The
render check does not apply any states; it checks that rendering succeeds and
that requisites refer to existing states. Use --all to also render each grain
choice on its own. Salt is needed for the render check, and pytest is needed
for the Python tests.
