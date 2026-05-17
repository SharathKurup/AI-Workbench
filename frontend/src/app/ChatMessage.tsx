import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useState } from 'react';
import { FiUser, FiCpu, FiCopy, FiCheck, FiThumbsUp, FiThumbsDown } from 'react-icons/fi';

interface ChatMessageProps {
    message: string;
    isAI: boolean;
    timestamp?: Date;
    isLoading?: boolean;
    showDateSeparator?: boolean;
    showAvatar?: boolean;
    isConsecutive?: boolean;
}

export default function ChatMessage({
                                        message,
                                        isAI,
                                        timestamp,
                                        isLoading,
                                        showDateSeparator,
                                        showAvatar = true,
                                        isConsecutive = false
                                    }: ChatMessageProps) {
    const [copied, setCopied] = useState(false);
    const [liked, setLiked] = useState<boolean | null>(null);
    const [imageError, setImageError] = useState(false);

    const formatTime = (date?: Date) => {
        if (!date) return '';
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    };

    const formatDate = (date?: Date) => {
        if (!date) return '';
        const today = new Date();
        const yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);

        if (date.toDateString() === today.toDateString()) return 'Today';
        if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';
        return date.toLocaleDateString([], { month: 'short', day: 'numeric' });
    };

    const handleCopy = async () => {
        await navigator.clipboard.writeText(message);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };

    const Avatar = () => {
        if (!showAvatar) return <div className="w-7" />; // Spacer for consecutive messages

        if (isAI) {
            return (
                <div className="relative shrink-0">
                    <div className="w-7 h-7 rounded-full bg-gradient from-blue-500 to-purple-600 flex items-center justify-center text-white shadow-lg ring-2 ring-blue-500/20">
                        <FiCpu size={14} />
                    </div>
                    <div className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 bg-green-500 rounded-full border-2 border-gray-900"></div>
                </div>
            );
        }
        return (
            <div className="w-7 h-7 rounded-full bg-gradient from-gray-600 to-gray-700 flex items-center justify-center text-white shadow-lg shrink-0">
                <FiUser size={12} />
            </div>
        );
    };

    // Improved loading state with better animation
    if (isLoading) {
        return (
            <div className="flex gap-2 animate-fadeIn">
                <Avatar />
                <div className="bg-gray-800/50 backdrop-blur-sm border border-gray-700 rounded-2xl px-4 py-2.5">
                    <div className="flex gap-1.5 items-center">
                        <span
                            className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                            style={{ animationDelay: '0ms' }}
                        ></span>
                        <span
                            className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                            style={{ animationDelay: '150ms' }}
                        ></span>
                        <span
                            className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                            style={{ animationDelay: '300ms' }}
                        ></span>
                        <span className="text-xs text-gray-400 ml-1">AI is typing</span>
                    </div>
                </div>
            </div>
        );
    }

    // Determine bubble border radius based on consecutive messages
    const getBubbleStyles = () => {
        if (isAI) {
            if (isConsecutive) {
                return "rounded-2xl rounded-tl-md";
            }
            return "rounded-2xl";
        } else {
            if (isConsecutive) {
                return "rounded-2xl rounded-tr-md";
            }
            return "rounded-2xl";
        }
    };

    return (
        <>
            {/* Date Separator - Made more visible */}
            {showDateSeparator && timestamp && (
                <div className="flex justify-center my-4">
                    <div className="relative">
                        <div className="absolute inset-0 flex items-center">
                            <div className="w-full border-t border-gray-800"></div>
                        </div>
                        <div className="relative flex justify-center">
                            <span className="bg-black px-3 py-0.5 text-xs text-gray-400 rounded-full border border-gray-800">
                                {formatDate(timestamp)}
                            </span>
                        </div>
                    </div>
                </div>
            )}

            {/* Message */}
            <div className={`flex gap-2 ${isAI ? 'justify-start' : 'justify-end'}`}>
                {isAI && <Avatar />}

                <div className={`max-w-[85%] ${!isAI && 'order-1'}`}>
                    {/* Sender name - only show for first in group */}
                    {showAvatar && (
                        <div className={`text-xs text-gray-500 mb-1 px-1 ${isAI ? 'text-left' : 'text-right'}`}>
                            <span className="font-medium">{isAI ? 'AI Assistant' : 'You'}</span>
                            {timestamp && (
                                <span className="ml-2 text-gray-600">{formatTime(timestamp)}</span>
                            )}
                        </div>
                    )}

                    {/* Message bubble */}
                    <div className="group relative">
                        <div
                            className={`px-3 py-2 ${getBubbleStyles()} transition-all duration-200 ${
                                isAI
                                    ? "bg-gray-800/80 backdrop-blur-sm border border-gray-700 hover:border-gray-600"
                                    : "bg-gradient from-blue-500 to-blue-600 text-white shadow-md hover:shadow-lg"
                            }`}
                        >
                            <div className={`prose prose-sm max-w-none 
                                ${isAI ? 'prose-invert' : 'prose-white'}
                                [&>h1]:text-lg [&>h1]:font-bold [&>h1]:mt-2 [&>h1]:mb-1
                                [&>h2]:text-base [&>h2]:font-semibold [&>h2]:mt-2 [&>h2]:mb-1
                                [&>h3]:text-sm [&>h3]:font-medium [&>h3]:mt-1.5 [&>h3]:mb-0.5
                                [&>p]:my-1 [&>p]:leading-relaxed
                                [&>ul]:my-1 [&>ul]:pl-4
                                [&>ol]:my-1 [&>ol]:pl-4
                                [&>li]:my-0
                                [&>strong]:text-blue-300 [&>strong]:font-semibold
                                [&>em]:text-gray-300
                                [&>blockquote]:border-l-4 [&>blockquote]:border-blue-500 [&>blockquote]:pl-3 [&>blockquote]:my-1 [&>blockquote]:text-gray-300
                                [&>hr]:my-2 [&>hr]:border-gray-700
                                [&>a]:text-blue-400 [&>a]:hover:underline
                                [&>code]:bg-black/30 [&>code]:px-1 [&>code]:py-0.5 [&>code]:rounded [&>code]:text-xs
                                [&>pre]:bg-black/30 [&>pre]:p-2 [&>pre]:rounded-lg [&>pre]:my-1 [&>pre]:overflow-x-auto`}
                            >
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm]}
                                    components={{
                                        p: ({children}) => <p className="my-0! leading-relaxed">{children}</p>,
                                        img: ({src, alt}) => {
                                            if (imageError) return <span className="text-red-400 text-xs">📷 [Image failed]</span>;
                                            return (
                                                <img
                                                    src={src}
                                                    alt={alt || 'Image'}
                                                    className="max-w-full rounded-lg my-1 cursor-pointer hover:opacity-90 transition-opacity"
                                                    onError={() => setImageError(true)}
                                                />
                                            );
                                        },
                                    }}
                                >
                                    {message.trim()}
                                </ReactMarkdown>
                            </div>
                        </div>

                        {/* Action buttons - only for AI messages and not consecutive */}
                        {isAI && showAvatar && (
                            <div className="absolute -bottom-5 right-0 opacity-0 group-hover:opacity-100 transition-opacity flex gap-0.5 bg-gray-800 rounded-lg p-0.5 shadow-lg z-10">
                                <button
                                    onClick={handleCopy}
                                    className="p-1 hover:bg-gray-700 rounded transition-colors"
                                    title="Copy message"
                                >
                                    {copied ? <FiCheck size={10} className="text-green-400" /> : <FiCopy size={10} className="text-gray-400" />}
                                </button>
                                <button
                                    onClick={() => setLiked(true)}
                                    className={`p-1 hover:bg-gray-700 rounded transition-colors ${liked === true ? 'text-blue-400' : 'text-gray-400'}`}
                                    title="Like"
                                >
                                    <FiThumbsUp size={10} />
                                </button>
                                <button
                                    onClick={() => setLiked(false)}
                                    className={`p-1 hover:bg-gray-700 rounded transition-colors ${liked === false ? 'text-red-400' : 'text-gray-400'}`}
                                    title="Dislike"
                                >
                                    <FiThumbsDown size={10} />
                                </button>
                            </div>
                        )}
                    </div>
                </div>

                {!isAI && <Avatar />}
            </div>
        </>
    );
}