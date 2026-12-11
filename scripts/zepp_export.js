// Downloads your whole weight history from the Zepp Life cloud as zepp-weights.json.
//
// Sign in at https://watchface.zepp.com/ with the account you use in Zepp Life, open the
// browser console there (Ctrl+Shift+I), paste this file and press Enter. Then load the
// download with scripts/import_zepp.py. The API is unofficial and may change without notice.
// The session token is read from the page's cookies and is not written to the file.
(async () => {
  const c = document.cookie;
  const info = c.match("hm-user-login-info=(.*?)(;|$)")?.[1]?.replaceAll("%2C", ",");
  const cred = info ? JSON.parse(decodeURI(info)).token_info : {
    user_id: c.match("userid=(.*?)(;|$)")?.[1],
    app_token: c.match("apptoken=(.*?)(;|$)")?.[1],
  };
  if (!cred?.user_id || !cred?.app_token) return console.log("Not signed in: no token in the cookies.");
  const user = cred.user_id;
  // Without the app name the weight endpoint answers 500.
  const headers = { apptoken: cred.app_token, appname: "com.xiaomi.hm.health", appplatform: "android_phone" };
  const page = (host, member, to) =>
    fetch(`https://${host}/users/${user}/members/${member}/weightRecords?limit=200&toTime=${to}`, { headers });
  const now = Math.floor(Date.now() / 1000);

  // The account lives in one region; the others answer with an error.
  let host = null;
  for (const h of ["api-mifit-us3.zepp.com", "api-mifit.zepp.com", "api-mifit-us2.zepp.com", "api-mifit-de2.zepp.com"]) {
    try {
      if ((await page(h, -1, now)).ok) { host = h; break; }
    } catch {}
  }
  if (!host) return console.log("No Zepp server accepted the token.");

  let members = [];
  try {
    const r = await fetch(`https://${host}/huami.health.scale.familymember.get.json`, {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/x-www-form-urlencoded" },
      body: `fuid=all&userid=${user}`,
    });
    members = (await r.json())?.data?.list ?? [];
  } catch (e) {
    console.log("Family members not available:", e.message);
  }

  const records = {};
  for (const member of new Set([-1, ...members.map((m) => m.fuid)])) {
    const items = [];
    for (let to = now; to > 0;) {
      const r = await page(host, member, to);
      if (!r.ok) { console.log("member", member, "stopped at", to, "with HTTP", r.status); break; }
      const d = await r.json();
      items.push(...(d.items ?? []));
      if (!d.items?.length || !(d.next > 0) || d.next >= to) break;
      to = d.next;
    }
    records[member] = items;
    console.log("member", member, items.length, "records");
  }

  const blob = new Blob([JSON.stringify({ host, members, records })], { type: "application/json" });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "zepp-weights.json" });
  a.click();
  console.log("Saved zepp-weights.json");
})();
