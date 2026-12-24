"use strict";
/* eslint no-template-curly-in-string: "off" -- electron-builder fills in ${ext} and ${arch} itself */
// What tools/desktop.py makes with electron-builder: a one-click installer for Windows, a .dmg per Mac processor, a .deb and
// an AppImage. None of them is signed with a certificate (docs/DEVELOPING.md, "The desktop app").
module.exports = {
  appId: "io.github.imransetiadi.codeboy",
  productName: "CodeBoy",
  copyright: "Copyright 2026 Imran Setiadi",
  directories: { output: "dist", buildResources: "build" },
  files: ["main.js", "preload.js", "lib/**", "start/**", "package.json"],
  extraResources: ["claude-code-mini.py", "python.tar.gz", "python.json", "window.json", "icon.png", "LICENSE.txt", "THIRD-PARTY.txt"].map((f) => ({ from: `build/${f}`, to: f })),
  electronLanguages: ["en-US", "en", "id"],
  electronFuses: { runAsNode: false, enableNodeOptionsEnvironmentVariable: false, onlyLoadAppFromAsar: true, enableCookieEncryption: false },
  toolsets: { appimage: "1.0.3" },  // starts without libfuse2, which Ubuntu no longer has
  publish: null,
  win: { target: [{ target: "nsis", arch: ["x64"] }], icon: "build/icon.ico" },
  nsis: {
    guid: "c050621d-9379-5122-930b-8225a2ae09d3",  // what Windows knows this app by, for good: a new installer replaces the app with this id
    oneClick: true, perMachine: false, artifactName: "codeboy-windows.${ext}", shortcutName: "CodeBoy",
    createDesktopShortcut: true, createStartMenuShortcut: true, deleteAppDataOnUninstall: false, include: "installer.nsh", differentialPackage: false,
  },
  mac: {
    target: ["dmg"], category: "public.app-category.developer-tools", icon: "build/icon.png", artifactName: "codeboy-mac-${arch}.${ext}",
    identity: "-", hardenedRuntime: false, gatekeeperAssess: false, notarize: false,  // "-": signed without a certificate, which Apple silicon insists on
    extendInfo: { CFBundleDocumentTypes: [{ CFBundleTypeName: "Folder", CFBundleTypeRole: "Editor", LSItemContentTypes: ["public.folder"], LSHandlerRank: "Alternate" }] },
  },
  dmg: { writeUpdateInfo: false },
  linux: {
    target: ["deb", "AppImage"], category: "Development", icon: "build/icon.png", executableName: "codeboy-app", maintainer: "Imran Setiadi <imransetiadi@users.noreply.github.com>",
    synopsis: "A coding assistant in its own window", artifactName: "codeboy-linux.${ext}",
    desktop: { entry: { Name: "CodeBoy", Keywords: "claude;ai;code;anthropic;", StartupWMClass: "codeboy" } },
  },
  deb: { packageName: "codeboy", recommends: ["git"], artifactName: "codeboy-ubuntu.${ext}" },
};
