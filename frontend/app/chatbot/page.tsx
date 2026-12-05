'use client';

import { Fragment, useState, useEffect, useRef } from 'react';
import Markdown from 'react-markdown';
import './chat.scss';
import FilterAside from '@/components/FilterAside/FilterAside';
import { FilterValues } from '../../interfaces/main';
import GameCard from '../../components/GameCard/GameCard';
import { sendMessage, getChatbotHistory, delChatbotHistory } from '../../lib/api';
import type { ChatGame, Game } from '../../interfaces/main';
import { useAuth } from '@/context/AuthContext';
import { useRouter } from 'next/navigation';

const SUGGESTIONS = [
  'Znajdź nową grę na podstawie mojej biblioteki',
  "O czym jest gra 'SUPERHOT'?",
  'Porównaj grę tekken 8 i mortal combat 11',
  'Znajdź w grę, w której buduje się bazę i strzela do zombie',
  'Zarekomenduj grę strategiczną do 100zł podobną do Age of Empires IV',
];

function toGame(g: ChatGame) {
  return {
    appid: g.appid,
    name: g.title,
    price: g.price,
    header_image: g.imgUrl,
    status: g.status || 0,
  };
}

function formatMarkdown(text: string): string {
  return text.replace(/\\n/g, '\n');
}

interface Message {
  from: 'user' | 'bot';
  text?: string;
  games?: Game[];
}

export default function ChatView() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [filterValues, setFilterValues] = useState<FilterValues>({});
  const { isLogged } = useAuth();
  const router = useRouter();
  const messagesContainerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
    if (!isLogged()) {
      router.push('/');
    }

    getChatbotHistory().then((response) => {
      const conversation: Message[] = [];

      for (let message of response.messages) {
        const userQuestion: Message = {
          from: 'user',
          text: message.request,
        };

        const botResponse: Message = {
          from: 'bot',
          text: message.response,
          games: message.games.map((game) => toGame(game)),
        };

        conversation.push(userQuestion);
        conversation.push(botResponse);
      }

      setMessages(conversation);
    });
  }, []);

  useEffect(() => {
    if (messagesContainerRef.current) {
      messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
    }
  }, [messages, typing]);

  const deleteHistory = () => {
    delChatbotHistory().then(() => {
      setMessages([]);
    });
  };

  const send = async (text: string) => {
    if (!text.trim() || typing) return;
    setMessages((m) => [...m, { from: 'user', text }]);
    setInput('');
    setTyping(true);

    const res = await sendMessage({ filters: filterValues, question: text });

    setTyping(false);

    if (!res?.success) {
      setMessages((m) => [
        ...m,
        {
          from: 'bot',
          text: 'Przepraszamy, coś poszło nie tak. Spróbuj ponownie.',
        },
      ]);
      return;
    }
    setMessages((m) => [...m, { from: 'bot', text: res.response, games: res.games?.map(toGame) }]);
  };

  return (
    <main className='Chat'>
      {filtersOpen && (
        <div className='Chat__aside'>
          <FilterAside onChange={setFilterValues} skipNames={['sorting', 'name']} />
        </div>
      )}
      <div className='Chat__main'>
        <div className='Chat__glow' />
        <div className='Chat__messages' ref={messagesContainerRef}>
          {messages.length === 0 ? (
            <div className='Chat__empty'>
              <div className='Chat__emptyChest'>
                <img className='Chat__emptyChestImg' src='/assets/chest-big.svg' alt='' />
              </div>
              <h1 className='Chat__emptyTitle'>Twój asystent gier</h1>
              <p className='Chat__emptySub'>
                Zapytaj mnie o cokolwiek z Twojej biblioteki — pomogę Ci znaleźć następną przygodę,
                śledzić osiągnięcia lub odkryć ukryte perełki
              </p>
              <div className='Chat__tryAsking'>
                <header className='Chat__tryAskingHeader'>
                  <img className='Chat__tryAskingSparkle' src='/assets/sparkle.svg' alt='' />
                  <span>SPRÓBUJ ZAPYTAĆ</span>
                </header>
                {SUGGESTIONS.map((s, i) => (
                  <button className='Chat__tryAskingItem' key={i} onClick={() => send(s)}>
                    <span className='Chat__tryAskingIcon'>
                      <img className='Chat__tryAskingIconImg' src='/assets/gamepad.svg' alt='' />
                    </span>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className='Chat__window'>
              {messages.map((m, i) => (
                <Fragment key={i}>
                  {m.text && (
                    <div className={`Chat__bubble Chat__bubble--${m.from}`}>
                      {m.from === 'bot' ? <Markdown>{formatMarkdown(m.text)}</Markdown> : m.text}
                    </div>
                  )}
                  {m.games && m.games.length > 0 && (
                    <div className='Chat__windowGames'>
                      {m.games.map((g) => (
                        <GameCard key={g.appid} game={g} />
                      ))}
                    </div>
                  )}
                </Fragment>
              ))}
              {typing && (
                <div className='Chat__bubble Chat__bubble--typing'>
                  <span className='Chat__bubbleDot' />
                  <span className='Chat__bubbleDot' />
                  <span className='Chat__bubbleDot' />
                </div>
              )}
            </div>
          )}
        </div>
        <div className='Chat__inputWrapper'>
          <form
            className='Chat__input'
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <button
              type='button'
              className='Chat__inputButtons'
              onClick={() => setFiltersOpen((o) => !o)}
              aria-label='Przełącz filtry'
            >
              <img className='Chat__inputImg' src='/assets/category.svg' alt='' />
            </button>
            <button
              type='button'
              className='Chat__inputButtons'
              onClick={() => deleteHistory()}
              aria-label='Przełącz filtry'
            >
              <img className='Chat__inputImg' src='/assets/bin.svg' alt='' />
            </button>
            <input
              className='Chat__inputField'
              placeholder='Napisz wiadomość...'
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type='submit' className='Chat__inputSend' aria-label='Wyślij'>
              <img className='Chat__inputSendImg' src='/assets/send.svg' alt='' />
            </button>
          </form>
        </div>
      </div>
    </main>
  );
}
