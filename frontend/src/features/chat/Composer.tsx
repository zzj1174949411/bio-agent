import { useState, type KeyboardEvent } from "react";

export function Composer({ onSend, disabled = false }: { onSend: (text: string) => void; disabled?: boolean }) {
  const [value, setValue] = useState("");
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault(); const text = value.trim(); if (!text || disabled) return;
    onSend(text); setValue("");
  };
  return <div className="composer"><textarea aria-label="消息" value={value} disabled={disabled} onChange={(event) => setValue(event.target.value)} onKeyDown={onKeyDown} placeholder="输入消息，Enter 发送，Shift+Enter 换行" /><button type="button" disabled={disabled || !value.trim()} onClick={() => { const text=value.trim(); if(text){onSend(text);setValue("");} }}>发送</button></div>;
}
