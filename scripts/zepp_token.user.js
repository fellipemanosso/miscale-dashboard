// ==UserScript==
// @name         Mi Scale Dashboard: Zepp token
// @description  Sends the Zepp session token to your dashboard, so it can keep syncing weigh-ins.
// @match        https://watchface.zepp.com/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      *
// @run-at       document-idle
// @version      1
// ==/UserScript==

// Install it in Tampermonkey or Violentmonkey, set the two values below, then sign in at
// https://watchface.zepp.com/ now and then (for example when the dashboard says the token
// expired). While that tab is open the script keeps sending the token whenever it changes.
//
// DASHBOARD: where the dashboard is, as this browser reaches it.
// SECRET: the same value as MISCALE_ZEPP_SECRET on the server.
(() => {
  const DASHBOARD = "http://127.0.0.1:8800";
  const SECRET = "";
  const EVERY_MINUTES = 30;

  function credentials() {
    const c = document.cookie;
    const info = c.match("hm-user-login-info=(.*?)(;|$)")?.[1]?.replaceAll("%2C", ",");
    const cred = info ? JSON.parse(decodeURI(info)).token_info : {
      user_id: c.match("userid=(.*?)(;|$)")?.[1],
      app_token: c.match("apptoken=(.*?)(;|$)")?.[1],
    };
    return cred?.user_id && cred?.app_token ? cred : null;
  }

  function send() {
    const cred = credentials();
    if (!cred) return console.log("[miscale] not signed in to Zepp");
    // Do not repeat what the dashboard already has.
    if (GM_getValue("sent") === cred.app_token) return;
    GM_xmlhttpRequest({
      method: "POST",
      url: DASHBOARD.replace(/\/$/, "") + "/api/zepp/token",
      headers: { "Content-Type": "application/json", "X-Zepp-Secret": SECRET },
      data: JSON.stringify({ token: cred.app_token, user: String(cred.user_id) }),
      onload: (r) => {
        if (r.status === 200) GM_setValue("sent", cred.app_token);
        console.log("[miscale] dashboard answered", r.status, r.status === 200 ? "" : r.responseText);
      },
      onerror: () => console.log("[miscale] could not reach the dashboard at", DASHBOARD),
    });
  }

  send();
  setInterval(send, EVERY_MINUTES * 60 * 1000);
})();
