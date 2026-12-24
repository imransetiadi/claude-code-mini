"use strict";
// Every text of the window is written as t("English", "Indonesian"), like T() in the Python parts.
let lang = "en";
const t = (en, id) => (lang === "id" ? id : en);
const setLang = (code) => { lang = code === "id" ? "id" : "en"; };
const getLang = () => lang;
module.exports = { t, setLang, getLang };
