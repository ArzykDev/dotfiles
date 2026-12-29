# Steam as a Flatpak

Games see the sandbox. Of the tools on the host's PATH, only `gamemoderun` also exists in there.

- FPS overlay: `MANGOHUD=1 %command%`, unless the `MangoHud:` line says it is already on. It needs
  `org.freedesktop.Platform.VulkanLayer.MangoHud` on the same branch as Steam's runtime
  (`flatpak info --show-runtime com.valvesoftware.Steam`). A runtime update that changes the branch is
  the usual reason the overlay disappears.
- Install GE-Proton through ProtonPlus (`com.vysp3r.ProtonPlus`), not the Flathub GE extension:
  Protontricks can't reach that one ("/app/share/... No such file").
- gamescope works only with that Flathub extension, so prefer `WINE_FULLSCREEN_FSR=1`.
- .NET (`dotnet40`, `dotnet48`) fails with status 67 because Proton's DLLs are write-protected links.
  Set `PROTON_DLL_COPY='*' %command%`, start the game once, quit, then run
  `flatpak run com.github.Matoking.protontricks <appid> -q --force dotnet48`.
