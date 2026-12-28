/**
 * "Play this on the map". The picture stands still until the reader presses a link to #map (or opens
 * an address that ends in it). Then the shared player starts from the beginning, once.
 */
import { useEffect, useMemo, useState } from 'preact/hooks';
import { replayScene, type Replay } from '../../scenes/ask';
import FlowPlayer from '../FlowPlayer';

type Props = { replay: Replay; recording: string };

export const MAP_ANCHOR = 'map';

export default function MapReplay({ replay, recording }: Props) {
  const scene = useMemo(() => replayScene(replay), [replay]);
  /** How often the reader has asked for the replay. Each time the player starts anew. */
  const [asked, setAsked] = useState(0);

  useEffect(() => {
    const play = () => setAsked((count) => count + 1);
    if (window.location.hash === `#${MAP_ANCHOR}`) play();
    const onClick = (event: MouseEvent) => {
      if ((event.target as Element).closest(`a[href="#${MAP_ANCHOR}"]`)) play();
    };
    document.addEventListener('click', onClick);
    return () => document.removeEventListener('click', onClick);
  }, []);

  return (
    <FlowPlayer key={asked} scene={scene} panels={{}} terms={{}} recording={recording} arrange="stacked" wideFrom={960} autoplay={asked > 0} main={false} />
  );
}
