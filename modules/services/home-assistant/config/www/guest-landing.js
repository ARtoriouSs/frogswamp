// Sends the Guest user to the Guest view of the Main dashboard. Loaded by frontend.extra_module_url in configuration.yaml
// HA opens a dashboard on its first view even when `visible` hides it from the user (Remote, for Main),
// and keeps a hidden view's tab while it is open. It only hides views, a guest can still reach any entity
const GUEST_USER_ID = "5333ed0a26804633b953d9786352922d";
const DASHBOARD = "/main-yaml";
const GUEST_VIEW = `${DASHBOARD}/guest`;
const WAIT_MS = 500;

const isGuest = () =>
  document.querySelector("home-assistant")?.hass?.user?.id === GUEST_USER_ID;

const redirect = () => {
  const path = location.pathname.replace(/\/$/, "");
  if (path !== DASHBOARD && !path.startsWith(`${DASHBOARD}/`)) return;
  if (path === GUEST_VIEW || !isGuest()) return;
  history.replaceState(null, "", GUEST_VIEW + location.search);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
};

// hass.user arrives a moment after the page loads, so check again until it's there
const start = () => {
  if (!document.querySelector("home-assistant")?.hass?.user) {
    setTimeout(start, WAIT_MS);
    return;
  }
  redirect();
  window.addEventListener("location-changed", redirect);
  window.addEventListener("popstate", redirect);
};
start();
