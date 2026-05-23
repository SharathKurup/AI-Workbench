"use client";
import ChatMessage from "@/app/ChatMessage";
import React, { useState, useRef, useEffect } from "react";

interface Message {
    role: "user" | "assistant";
    content: string;
    timestamp: Date;
    isStreaming?: boolean; 
}

export default function Home() {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState("");
    const [isLoading, setIsLoading] = useState(false);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLTextAreaElement>(null);
    const [textAreaHeight, setTextAreaHeight] = useState("auto");
    const [sessionId, setSessionId] = useState<string | null>(null);
    const [audioEnabled, setAudioEnabled] = useState(true); 

    // Auto-resize function
    const adjustTextAreaHeight = () => {
        if (inputRef.current) {
            inputRef.current.style.height = "auto";
            const newHeight = Math.min(inputRef.current.scrollHeight, 96); // Max 96px
            inputRef.current.style.height = `${newHeight}px`;
            setTextAreaHeight(`${newHeight}px`);
        }
    };

    // Auto-scroll to bottom when new messages arrive
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "auto" });
    }, [messages]);

    // Autofocus input on page load
    useEffect(() => {
        inputRef.current?.focus();
    }, []);

    // Adjust height when input changes
    useEffect(() => {
        adjustTextAreaHeight();
    }, [input]);

    const handleSend = async () => {
        if (!input.trim() || isLoading) return;

        const userInput = input;
        const userMsg: Message = {
            role: "user",
            content: userInput,
            timestamp: new Date()
        };

        setMessages(prev => [...prev, userMsg]);
        setInput("");
        setIsLoading(true);

        if (inputRef.current) inputRef.current.style.height = "auto";

        // Add empty assistant bubble immediately
        setMessages(prev => [...prev, {
            role: "assistant",
            content: "",
            timestamp: new Date(),
            isStreaming: true
        }]);
        
        let fullContent = "";
        try {
            console.log("Sending message to backend:", userInput, "Session ID:", sessionId);
            const response = await fetch("http://127.0.0.1:8000/chat/stream", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ content: userInput, session_id: sessionId })
            });

            if (!response.ok) throw new Error(`HTTP error: ${response.status}`);

            const newSessionId = response.headers.get("X-Session-Id");
            console.log("Received session ID:", newSessionId);
            if (newSessionId) setSessionId(newSessionId);

            const reader = response.body!.getReader();
            const decoder = new TextDecoder();
            let buffer = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                buffer = lines.pop() ?? "";  // keep incomplete line in buffer

                for (const line of lines) {
                    if (!line.startsWith("data: ")) continue;
                    try {
                        const data = JSON.parse(line.slice(6));
                        if (data.done) {
                            if (data.audio && audioEnabled) {
                                try {
                                    const audioBytes = Uint8Array.from(
                                        atob(data.audio), c => c.charCodeAt(0)
                                    );
                                    const blob = new Blob([audioBytes], { type: 'audio/wav' });
                                    const url = URL.createObjectURL(blob);
                                    const audio = new Audio(url);
                                    audio.play();
                                    audio.onended = () => URL.revokeObjectURL(url);
                                } catch (e) {
                                    console.error("Audio playback error", e);
                                }
                            }
                            break;
                        }

                        // inside the streaming loop, update fullContent:
                        setMessages(prev => {
                            const updated = [...prev];
                            const newContent = updated[updated.length - 1].content + data.token;
                            fullContent = newContent;  // track full content
                            updated[updated.length - 1] = {
                                ...updated[updated.length - 1],
                                content: newContent,
                                isStreaming: false
                            };
                            return updated;
                        });
                    } catch {
                        // incomplete JSON chunk, skip
                    }
                }
            }
        } catch (error) {
            console.error("Streaming error", error);
            setMessages(prev => {
                const updated = [...prev];
                updated[updated.length - 1] = {
                    ...updated[updated.length - 1],
                    content: "Sorry, I encountered an error. Please try again."
                };
                return updated;
            });
        } finally {
            setIsLoading(false);
            inputRef.current?.focus();
            // await playAudio(fullContent);  // trigger TTS after streaming done
        }
    };

    const playAudio = async (content: string) => {
        if (!audioEnabled) return;
        try {
            const response = await fetch("http://127.0.0.1:8000/tts", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ content, session_id: sessionId })
            });
            if (!response.ok) return;
            const audioBlob = await response.blob();
            const audioUrl = URL.createObjectURL(audioBlob);
            const audio = new Audio(audioUrl);
            audio.play();
            audio.onended = () => URL.revokeObjectURL(audioUrl); // cleanup
        } catch (error) {
            console.error("Audio playback error", error);
        }
    };

    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            !isLoading && handleSend();
        }
    };

    const shouldShowDateSeparator = (currentMessage: Message, index: number) => {
        if (index === 0) return true;
        const prevMessage = messages[index - 1];
        return currentMessage.timestamp?.toDateString() !== prevMessage.timestamp?.toDateString();
    };

    const shouldShowAvatar = (currentMessage: Message, index: number) => {
        if (index === 0) return true;
        const prevMessage = messages[index - 1];
        return prevMessage.role !== currentMessage.role;
    };

    return (
        <main className="flex flex-col h-screen bg-black">
            <div className="max-w-3xl mx-auto w-full h-full flex flex-col">
                {/* Header - Simplified */}
                <header className="p-3 border-b border-gray-800 bg-black/95 sticky top-0 z-10">
                    {/*<h1 className="text-center text-lg font-semibold bg-gradient from-blue-400 to-purple-400 bg-clip-text text-transparent">*/}
                    {/*    AI Workbench*/}
                    {/*</h1>*/}
                    {/*<button*/}
                    {/*    onClick={() => setAudioEnabled(prev => !prev)}*/}
                    {/*    className={`p-1.5 rounded-lg transition-all ${*/}
                    {/*        audioEnabled*/}
                    {/*            ? 'bg-blue-600 text-white'*/}
                    {/*            : 'bg-gray-800 text-gray-400 hover:text-white'*/}
                    {/*    }`}*/}
                    {/*    title={audioEnabled ? "Disable audio" : "Enable audio"}*/}
                    {/*>*/}
                    {/*    {audioEnabled ? '🔊' : '🔇'}*/}
                    {/*</button>*/}
                    <div className="flex items-center justify-between">
                        <div className="w-8" />  {/* spacer */}
                        <h1 className="text-center text-lg font-semibold ...">AI Workbench</h1>
                        <button
                            onClick={() => setAudioEnabled(prev => !prev)}
                            className={`p-1.5 rounded-lg transition-all ${
                                audioEnabled
                                    ? 'bg-blue-600 text-white'
                                    : 'bg-gray-800 text-gray-400 hover:text-white'
                            }`}
                            title={audioEnabled ? "Disable audio" : "Enable audio"}
                        >
                            {audioEnabled ? '🔊' : '🔇'}
                        </button>
                    </div>
                    {isLoading && (
                        <div className="text-center mt-1">
                            <span className="text-xs text-gray-500 animate-pulse">AI is thinking...</span>
                        </div>
                    )}
                </header>

                {/* Chat Area - Properly anchored */}
                <div className="flex-1 overflow-y-auto px-4 py-3 flex flex-col">
                    {messages.length === 0 ? (
                        <div className="h-full flex items-center justify-center">
                            <div className="text-center text-gray-500">
                                <div className="text-4xl mb-2">💬</div>
                                <p className="text-sm">Send a message to start</p>
                                <p className="text-xs text-gray-600 mt-2">Press Enter to send</p>
                            </div>
                        </div>
                    ) : (
                        <div className="space-y-2 mt-auto">
                            {messages.map((message, index) => (
                                <ChatMessage
                                    key={index}
                                    message={message.content}
                                    isAI={message.role === "assistant"}
                                    timestamp={message.timestamp}
                                    showDateSeparator={shouldShowDateSeparator(message, index)}
                                    showAvatar={shouldShowAvatar(message, index)}
                                    isConsecutive={index > 0 && messages[index - 1].role === message.role}
                                    isLoading={message.isStreaming && message.content === ""}
                                />
                            ))}
                            <div ref={messagesEndRef} />
                        </div>
                    )}
                </div>

                {/* Input Area - Subtle and non-dominant */}
                <footer className="p-3 border-t border-gray-800 bg-black/95">
                    <div className="flex gap-2 items-end bg-gray-900/50 rounded-xl p-2 focus-within:ring-1 focus-within:ring-blue-500/50 transition-all">
        <textarea
            ref={inputRef}
            placeholder="Send a message..."
            className="flex-1 bg-transparent border-0 text-white text-sm resize-none outline-none font-sans max-h-24"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={isLoading}
            rows={1}
            style={{
                height: textAreaHeight,
                overflowY: 'auto'
            }}
        />
                        <button
                            onClick={handleSend}
                            disabled={isLoading || !input.trim()}
                            className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all
                ${isLoading || !input.trim()
                                ? 'bg-gray-700 text-gray-400 cursor-not-allowed'
                                : 'bg-blue-600 text-white hover:bg-blue-700'
                            }`}
                        >
                            {isLoading ? (
                                <div className="flex items-center gap-1">
                                    <div className="w-3 h-3 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                                    <span>Send</span>
                                </div>
                            ) : (
                                'Send'
                            )}
                        </button>
                    </div>

                    {/* Cleaner hint text - less crowded */}
                    <div className="text-center text-xs text-gray-600 mt-2">
                        <span>⏎ Enter to send</span>
                        <span className="mx-2">•</span>
                        <span>⇧ Shift+Enter for new line</span>
                        <span className="mx-2">•</span>
                        <span>🤖 AI may make mistakes</span>
                    </div>
                </footer>
            </div>
        </main>
    );
}