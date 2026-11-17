export type ModelConnection={id:string;label:string;provider:string;base_url:string;revision:number;read_only:boolean;credential_configured:boolean;credential_error?:string;model_count:number};
export type ModelCandidate={id:string;display_name:string;context_window?:number|null;max_output_tokens?:number|null;tools_supported?:boolean|null;reasoning_supported?:boolean|null;json_schema_supported?:boolean|null};
export type ModelCatalog={items:ModelCandidate[];connection_revision:number;observed_at:string|null};
export type ConnectionPayload={label:string;provider:string;base_url:string};
export type EnableModelPayload={model:string;expected_revision:number;label?:string;structured_method?:string;thinking?:string};
export const modelLabel=(profile:{label:string;model?:string;connection_label?:string})=>profile.model?`${profile.connection_label??profile.label} · ${profile.model}`:profile.label;
export const connectionFailure=(error:unknown)=>{
 const code=(error as {code?:string})?.code;
 const messages:Record<string,string>={CONNECTION_REVISION_CONFLICT:'连接已被其他页面修改。草稿已保留，请重新选择连接后再保存。',CONNECTION_IN_USE:'请先禁用该连接下的所有型号，再删除连接。',MODEL_CATALOG_UNSUPPORTED:'该接口不提供型号列表，可以在下方手动添加型号。',MODEL_CATALOG_TIMEOUT:'获取型号超时，请稍后重试。',MODEL_AUTH_FAILED:'认证失败，请检查此连接的 API Key。',MODEL_NOT_CONFIGURED:'请先配置此连接的 API Key。',SECRET_STORE_UNAVAILABLE:'系统凭据库不可用，连接已保存，请重新输入凭据后重试。',PROFILE_READ_ONLY:'环境连接的地址和凭据只读，可以获取并启用其他型号。',MODEL_CATALOG_REDIRECT:'接口返回了重定向，请核对并填写最终 API 地址。',MODEL_CATALOG_INVALID:'接口返回的型号列表格式无效，可改用手动型号。',MODEL_CATALOG_TOO_LARGE:'型号列表超过读取上限，请使用手动型号。'};
 return messages[code??'']??'操作失败，请核对接口地址、协议及连接状态后重试。';
};
