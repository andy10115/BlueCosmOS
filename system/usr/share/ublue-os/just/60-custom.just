# BlueCosmOS-specific commands. Prefixes avoid collisions with UBlue recipes.
[group('BlueCosmOS')]
bluecosmos-status:
    bootc status

[group('BlueCosmOS')]
bluecosmos-update:
    sudo uupd

[group('BlueCosmOS')]
bluecosmos-rollback:
    sudo bootc rollback
    @echo "Reboot to activate the previous deployment."

[group('BlueCosmOS')]
bluecosmos-brew-setup:
    sudo systemctl start brew-setup.service

[group('BlueCosmOS')]
bluecosmos-brew-bundle:
    brew bundle --file=/usr/share/bluecosmos/Brewfile

[group('BlueCosmOS')]
bluecosmos-flathub:
    flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
