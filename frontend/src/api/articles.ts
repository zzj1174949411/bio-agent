export type ArticleMetadata = { title: string | null; authors: string[]; doi: string | null; year: number | null; tags: string[]; reading_status: 'unread' | 'reading' | 'read'; favorite: boolean; revision: number; updated_at: string | null };
export type MetadataUpdate = Omit<ArticleMetadata, 'revision' | 'updated_at'> & { expected_revision: number };
export type Article = { id: string; base_id: string; filename: string; created_at: string; metadata: ArticleMetadata; duplicate_doi: boolean };
export type ArticleNote = { id: string; document_id: string; base_id: string; kind: 'personal' | 'source_comment' | 'research'; source_status?: 'valid' | 'stale' | 'none'; source_content?: unknown; body: string; revision: number; created_at: string; updated_at: string };
export type ArticlePage<T> = {items:T[];total:number;limit:number;offset:number};
