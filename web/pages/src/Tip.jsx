// A small round button with an explanation. Floating UI only finds the place for it.
// What opens and closes it is written here, because the package with those parts,
// @floating-ui/react, is no longer maintained.
import { arrow, autoUpdate, flip, shift, useFloating } from "@floating-ui/react-dom";
import { useEffect, useId, useRef } from "react";

export function Tip({ name, open, onOpen, children }) {
  const id = useId();
  const box = useRef(null), point = useRef(null);
  const { refs, floatingStyles, middlewareData, placement } = useFloating({
    open,
    placement: "top",
    middleware: [flip({ padding: 6 }), shift({ padding: 6 }), arrow({ element: point, padding: 14 })],
    whileElementsMounted: autoUpdate, // also follows the button when the scene moves it
  });

  useEffect(() => {
    if (!open) return;
    const escape = (event) => { if (event.key === "Escape") onOpen(false); };
    const outside = (event) => { if (!box.current.contains(event.target)) onOpen(false); };
    window.addEventListener("keydown", escape);
    window.addEventListener("pointerdown", outside, true);
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("pointerdown", outside, true);
    };
  }, [open]);

  const mouse = (yes) => (event) => { if (event.pointerType === "mouse") onOpen(yes); };
  return (
    <div className="hint" ref={box} data-open={open || undefined} onPointerEnter={mouse(true)} onPointerLeave={mouse(false)}>
      <button
        type="button" ref={refs.setReference} aria-label={name} aria-describedby={open ? id : undefined}
        onFocus={(event) => { if (event.target.matches(":focus-visible")) onOpen(true); }}
        onBlur={() => onOpen(false)}
        // A mouse has opened it before the click. A finger or the Enter key opens and closes.
        onClick={(event) => onOpen(event.nativeEvent.pointerType === "mouse" || !open)}
      />
      {open && (
        <div
          className="tip" role="tooltip" id={id} ref={refs.setFloating} style={floatingStyles} data-side={placement}
          // On a small screen it may cover the next button. A finger puts it away.
          onClick={(event) => { if (event.nativeEvent.pointerType !== "mouse") onOpen(false); }}
        >
          <i ref={point} style={{ left: middlewareData.arrow?.x }} />
          <p><strong>{name}</strong>{children}</p>
        </div>
      )}
    </div>
  );
}
