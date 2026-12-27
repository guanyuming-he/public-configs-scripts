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
Please install Salt and Python, with jsonschema in python. Windows needs Salt
3007.1 or newer, and an elevated shell.

## Deploy salt files
You could either manually do this or use my ./scripts/deploy-salt-files.bash,
which replaces /srv/salt.
Again, your system is as secure as the user who can modify these files.

## OOBE script
First, cd scripts/oobe and invoke python(3) ./configure.py ask >./grains.json.
The script will ask you a bunch of questions and generate a file that describes
your system config in Salt grains.

Then, you generally should inspect the grains.json, before installing it as
/etc/salt/minion.d/grains.conf, either manually or via sudo ./apply.py <
grains.json (Linux only). apply.py also invokes salt for you; try --dry-run
first.

## Invoking salt
If you installed it manually, run salt-call --local state.apply. This should setup your
system in the background and generally should not fail.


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
4. KISS: a plain list or a directory layout is preferred over a new mechanism.
5. Cross-platform: the same data describes all my OSes. What an OS can't do is
   skipped with a warning, never a failure.

Before deploying changes, run ./scripts/check.bash (--all for every grain
choice). It also needs pytest.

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
An example is ./srv/salt/desktop/files/configurator, which configures the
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
biggest advantage of Spack it its not needing a specific system structure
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
Moreover, at this stage, I am more inclined to use Salt to install package
managers. It will be a good contribution to the literature if one could figure
out how to unit them together, but for now let it be.

# Implementation

## File structure
./srv/salt contains the salt config files (.sls, .jinja), as well as any file
to be deployed to the real system during salt invocations.  For example,
./srv/salt/desktop/files/configurator contains configurator script that salt
will use to setup desktop envs. 

By contrast, ./scripts contains scripts that are invoked before salt, to setup
salt or for other unrelated things. Anything that ends up on the system is
deployed by salt, so it lives in ./srv/salt.

In ./srv/salt, each immediate child dir is a category of configurations, such
as devel, desktop, ...  Each category will have its subcategories, recursively.
I maintain the grains to agree with this structure. For example,
./srv/salt/devel/languages/python.sls will be included if
grains.get('devel')['languages'] has 'python'.

Such leaf files only install packages. Configurations are states in the
directories that have an init.sls (e.g. ./srv/salt/devel/git.sls), and they
require the packages they need.

Such a leaf file only sets its state_id and category, then includes
./srv/salt/package.jinja.

Package names are logical. ./srv/salt/map.jinja and map_windows.jinja translate
them for each OS.


## OOBE script
By my data-driven principle, the OOBE script maintains a JSON schema that
describes all the grains as human-facing questions to ask. There's a linter
script in ./scripts/oobe/lint_grains.py that scans all sls files and make sure
every grain referenced in any of them is included in the JSON. But if you
decide to add new grains, you still have to provide information that a machine
cannot deduce such as a question for that grain.

The OOBE script will read the schema and grain defns and ask questions
accordingly. For each question, the script will preview which packages would be
installed for each choice. This operation is rootless: Salt is called to render
the states only without applying them. As a drawback, one cannot see the real
pkg names given by the system's pkg manager, and one cannot see which are
already installed in the system.
