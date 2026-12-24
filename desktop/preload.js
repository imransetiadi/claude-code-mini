"use strict";
// What the pages can ask the window for. main.js checks for every call which page it comes from: the start page (start/) may set
// things up, the page of claude-code-mini may only open the folder dialog and "This app".
const { contextBridge, ipcRenderer } = require("electron");

const call = (name) => (...args) => ipcRenderer.invoke(name, ...args);
if (location.protocol === "file:") {
  contextBridge.exposeInMainWorld("ccmStart", {
    state: call("state"), link: call("link"), saveKey: call("save-key"), pickFolder: call("pick-folder"), openRecent: call("open-recent"),
    retry: call("retry"), repair: call("repair"), rollback: call("rollback"), restart: call("restart"), showFiles: call("show-files"),
    onState: (fn) => { ipcRenderer.on("state", (e, s) => fn(s)); },
  });
} else {
  contextBridge.exposeInMainWorld("ccmDesktop", {
    platform: process.platform, pickFolder: call("pick-folder"), about: call("about"), focus: call("focus"), theme: call("theme"),
    onOpenFolder: (fn) => { ipcRenderer.on("open-folder", (e, folder) => fn(folder)); },
  });
}
