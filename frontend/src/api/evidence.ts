import type { EvidenceRef } from './knowledge';
export type EvidenceBundle = {id:string;turn_id:string;ask_id:string;items:Array<{reference:EvidenceRef;quote:string;context:string|null}>};
