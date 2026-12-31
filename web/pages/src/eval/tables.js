// The stored evaluations that the pages show, in the order in which the code changed. docs/fixes.md
// plugins.js looks at the same ones while the pages are built. Other tables may lie beside them.
const camera = [["camera", "카메라를 건드림"], ["warm", "따뜻한 빛"], ["cold", "차가운 빛"], ["dim", "빛 25%"]];
const with100 = (folder) => camera.map(([file, name]) => [`${folder}${file}`, `${name} · 시드 100–129`]);

// errors: docs/demo/day14/figure.json
export const groupsOf = (errors) => ({
  "배치만 바꿈 · 시드 100–129": [
    ["day12/layout", "고치기 전(v0.9)", "v0.9"],
    ["day13/fix1_layout", "수납장의 각도를 읽음(D-01)", "D-01"],
    ["day13/fix2_layout", "밀리는 만큼 미리 옮김(D-06)", "D-06"],
    ["day13/fix3_layout", "작은 마커를 다시 찾음(D-02)", "D-02"],
    ["day13/fix4_layout", "손목이 한계면 기울임(D-03)", "D-03"],
    ["day13/v091_same_layout", "v0.9.1", "v0.9.1"],
  ],
  "배치만 바꿈 · 시드 200–229": [
    ["day13/v09_new_layout", "고치기 전(v0.9)", "v0.9"],
    ["day13/v091_new_layout", "v0.9.1", "v0.9.1"],
  ],
  "카메라나 빛도 바꿈 · v0.9": [...with100("day12/"), ["day13/v09_new_camera", "카메라를 건드림 · 시드 200–229"]],
  "카메라나 빛도 바꿈 · v0.9.1": [
    ...with100("day13/v091_same_"),
    ...camera.map(([file, name]) => [`day13/v091_new_${file}`, `${name} · 시드 200–229`]),
  ],
  "v0.9.1에 오차를 넣음 · 시드 200–229": errors.rows.map(({ name, table }) => [`day14/${table.replace(/\.csv$/, "")}`, name]),
});
