/** The player of the text flow with its switch "LLM off", which replaces the last two steps by one. */
import { useState } from 'preact/hooks';
import type { Panel, Scene, Step } from '../../lib/scene';
import FlowPlayer, { type TermText } from '../FlowPlayer';

type Props = {
  scene: Scene;
  /** The one step that stands for the last two when no LLM is used. */
  offStep: Step;
  panels: Record<string, Panel>;
  terms: Record<string, TermText>;
  recording: string;
};

export default function TextFlowPlayer({ scene, offStep, ...rest }: Props) {
  const [off, setOff] = useState(false);
  const shared = scene.steps.length - 2;
  const change = () => {
    const address = new URL(window.location.href);
    address.searchParams.set('step', String(shared + 1));
    window.history.replaceState(null, '', address);
    setOff(!off);
  };
  return (
    <>
      <div class="llm-switch js-only">
        <button type="button" role="switch" aria-checked={off} class="button" onClick={change}>
          <span class="knob" aria-hidden="true" />LLM off
        </button>
        <p class="quiet small">{off ? 'The end of the flow without a language model. This is the default today.' : 'See how the flow ends without a language model.'}</p>
      </div>
      {/* The key starts a fresh player, which opens at the step in the address. */}
      <FlowPlayer key={String(off)} scene={off ? { ...scene, steps: [...scene.steps.slice(0, shared), offStep] } : scene} {...rest} />
    </>
  );
}
