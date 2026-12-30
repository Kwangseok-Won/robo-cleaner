// What to call a commit: its first seven signs, and more only where another commit begins with the same ones.
// The tables may write one commit in different lengths, and a + tells that something was not committed.
export function namesOf(codes) {
  const idOf = (code) => code.replace(/\+$/, ""), ids = codes.map(idOf);
  return (code) => {
    const id = idOf(code), others = ids.filter((other) => !other.startsWith(id) && !id.startsWith(other));
    let length = 7;
    while (others.some((other) => other.startsWith(id.slice(0, length)))) length++;
    return id.slice(0, length);
  };
}
