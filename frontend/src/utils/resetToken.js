/** Remove a one-time token from the current history entry and return it for this flow. */
export function stripTokenFromUrl(href, history, parameter = "token") {
  const url = new URL(href);
  const token = url.searchParams.get(parameter);
  if (token === null) return null;

  url.searchParams.delete(parameter);
  const cleanUrl = `${url.pathname}${url.search}${url.hash}`;
  history.replaceState(history.state, "", cleanUrl);
  return token;
}

export function stripResetTokenFromUrl(href, history) {
  return stripTokenFromUrl(href, history, "token");
}
