import { indexRoads, type Road } from './h3Index'

self.onmessage = ({ data }: MessageEvent<{ roads: Road[]; res: number }>) => {
  self.postMessage(indexRoads(data.roads, data.res))
}
