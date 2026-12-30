import { Component } from "react";

// Shows the fallback when something inside cannot be loaded or drawn.
export class Boundary extends Component {
  state = {};
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}
