// Everything technical in the film comes from these generated files (see capture/).
import capture from '../data/capture.json';
import catalogue from '../data/catalogue.json';
import metrics from '../data/metrics.json';
import runs from '../data/runs.json';

export type Box = {x: number; y: number; w: number; h: number};
export type State = {searchbar: Box; results: Box; slots: Record<string, Box & {value: string}>; words: (Box & {text: string})[]; cards: (Box & {id: string})[]};
export type RunKey = 'intelligence' | 'truth' | 'timing';
export type Step = {step: number; word: string; slots: Record<string, unknown>; confidence: number; commit: string | null; searched_this_step: boolean; candidate_ids: string[]; changed_slots: string[]};
export type Product = {product_id: string; title: string; brand: string; category: string; colour: string; size: string; price: number};
export type Run = {words: string[]; steps: Step[]; products: Record<string, Product>; baseline: {final_id: string; searches: number}; finish: {final_id: string; early_words: number; searches_used: number}; target: string | null};

export const RUNS = runs as unknown as Record<RunKey, Run>;
export const STATES = capture as unknown as Record<RunKey, State[]>;
export const METRICS = metrics;
export const POINTS = catalogue as {id: string; x: number; y: number}[];

export const commitWord = (k: RunKey) => RUNS[k].steps.find((s) => s.commit)!.step;
export const searchWords = (k: RunKey) => RUNS[k].steps.filter((s) => s.searched_this_step).map((s) => s.step);
export const rupees = (n: number) => '₹' + n.toLocaleString('en-IN');
