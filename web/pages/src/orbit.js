// Turn a view with the mouse or with a finger.
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

// dragged.current tells whether the last press has turned the view. If not, it was a click.
export function orbit(camera, canvas, dragged = {}) {
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.maxPolarAngle = 1.5; // never from below the desk
  // A finger that goes up or down scrolls the page, and one that goes sideways turns the view.
  // The browser needs about 15 pixels to tell, so nothing turns before that.
  canvas.style.touchAction = "pan-y";
  let from = null, undecided = false;
  const down = ({ isPrimary, pointerType, clientX, clientY }) => {
    if (!isPrimary) return;
    from = [clientX, clientY];
    dragged.current = false;
    undecided = pointerType === "touch";
    controls.rotateSpeed = undecided ? 0 : 1;
  };
  const move = ({ isPrimary, clientX, clientY }) => {
    if (!isPrimary || !from) return;
    const [right, below] = [Math.abs(clientX - from[0]), Math.abs(clientY - from[1])];
    if (Math.max(right, below) > 5) dragged.current = true;
    if (!undecided || Math.max(right, below) < 16) return;
    undecided = false;
    if (right > below) controls.rotateSpeed = 1;
  };
  canvas.addEventListener("pointerdown", down);
  canvas.addEventListener("pointermove", move, true);
  const end = () => {
    canvas.removeEventListener("pointerdown", down);
    canvas.removeEventListener("pointermove", move, true);
    controls.dispose();
  };
  return { controls, end };
}
