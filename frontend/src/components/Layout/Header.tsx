import {
  MoonIconOutline,
  SunIconOutline,
  CodeBracketSquareIconOutline,
  InformationCircleIconOutline,
  TrashIconOutline,
  ArrowLeftIconOutline,
  ArrowDownTrayIconOutline,
} from '@neo4j-ndl/react/icons';
import { Button, SpotlightTarget, TextLink, Typography, useSpotlightContext, StatusIndicator } from '@neo4j-ndl/react';
import { useCallback, useContext, useEffect, useRef, useState, useMemo } from 'react';
import { IconButtonWithToolTip } from '../UI/IconButtonToolTip';
import { buttonCaptions, SKIP_AUTH, tooltips } from '../../utils/Constants';
import { ThemeWrapperContext } from '../../context/ThemeWrapper';
import { useCredentials } from '../../context/UserCredentials';
import { useLocation, useNavigate } from 'react-router';
import { useMessageContext } from '../../context/UserMessages';
import { RiChatSettingsLine } from 'react-icons/ri';
import ChatModeToggle from '../ChatBot/ChatModeToggle';
import { HeaderProp } from '../../types';
import { downloadClickHandler, getIsLoading } from '../../utils/Utils';
import Profile from '../User/Profile';
import { useAuth0 } from '@auth0/auth0-react';

const Header: React.FC<HeaderProp> = ({
  chatOnly,
  deleteOnClick,
  setOpenConnection,
  showBackButton,
  navigationLabel,
  navigationPath,
}) => {
  const { colorMode, toggleColorMode } = useContext(ThemeWrapperContext);
  const navigate = useNavigate();
  const { messages } = useMessageContext();
  const handleURLClick = useCallback((url: string) => {
    window.open(url, '_blank');
  }, []);
  const downloadLinkRef = useRef<HTMLAnchorElement>(null);
  const { loginWithRedirect, isAuthenticated } = useAuth0();
  const firstTourTarget = useRef<HTMLDivElement>(null);
  const { connectionStatus, showDisconnectButton, setConnectionStatus, setUserCredentials, setShowDisconnectButton } =
    useCredentials();
  const chatOnlyDisconnect = useCallback(() => {
    setConnectionStatus(false);
    setShowDisconnectButton(false);
    setUserCredentials({ uri: '', password: '', userName: '', database: '', email: '' });
    localStorage.removeItem('neo4j.connection');
    if (setOpenConnection) {
      setOpenConnection((prev) => ({ ...prev, openPopUp: true }));
    }
  }, [setConnectionStatus, setUserCredentials, setShowDisconnectButton, setOpenConnection]);
  const chatAnchor = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();
  const [showChatModeOption, setShowChatModeOption] = useState<boolean>(false);
  const { setIsOpen } = useSpotlightContext();
  const isFirstTimeUser = useMemo(() => {
    return localStorage.getItem('neo4j.connection') === null;
  }, []);
  useEffect(() => {
    if (!connectionStatus && isFirstTimeUser) {
      setIsOpen(true);
    }
  }, []);
  const onBackButtonClick = () => {
    navigate('/', { state: messages });
  };

  return (
    <>
      <div className='yungang-header'>
        <nav
          className='yungang-header__nav'
          role='navigation'
          data-testid='navigation'
          id='navigation'
          aria-label='main navigation'
        >
          <section className='yungang-header__brand'>
            <div className='yungang-logo' aria-hidden='true'>
              38
            </div>
            <div className='yungang-title-group'>
              <Typography variant='h4' className='yungang-title'>
                云冈第38窟空间级RAG问答平台
              </Typography>
              <Typography variant='body-small' className='yungang-subtitle'>
                Digital Heritage GraphRAG
              </Typography>
            </div>
          </section>
          {!chatOnly ? (
            <section className='yungang-header__actions'>
              <div className='yungang-connection-pill'>
                <StatusIndicator type={connectionStatus ? 'success' : 'danger'} />
                <span>{connectionStatus ? 'Neo4j 已连接' : 'Neo4j 未连接'}</span>
              </div>
              <div>
                <div className='yungang-header__iconbar'>
                  {!connectionStatus && setOpenConnection && (
                    <SpotlightTarget id='connectbutton' hasPulse indicatorVariant='border'>
                      <Button
                        type='button'
                        fill='outlined'
                        onClick={() => setOpenConnection((prev) => ({ ...prev, openPopUp: true }))}
                      >
                        {buttonCaptions.connectToNeo4j}
                      </Button>
                    </SpotlightTarget>
                  )}
                  {navigationLabel && navigationPath && (
                    <Button type='button' fill='outlined' onClick={() => navigate(navigationPath)}>
                      {navigationLabel}
                    </Button>
                  )}
                  <IconButtonWithToolTip
                    text={tooltips.documentation}
                    onClick={() => handleURLClick('https://neo4j.com/labs/genai-ecosystem/llm-graph-builder')}
                    size='large'
                    clean
                    placement='left'
                    label={tooltips.documentation}
                  >
                    <InformationCircleIconOutline className='n-size-token-7' />
                  </IconButtonWithToolTip>

                  <IconButtonWithToolTip
                    label={tooltips.github}
                    onClick={() => handleURLClick('https://github.com/neo4j-labs/llm-graph-builder/issues')}
                    text={tooltips.github}
                    size='large'
                    clean
                  >
                    <CodeBracketSquareIconOutline />
                  </IconButtonWithToolTip>
                  <IconButtonWithToolTip
                    label={tooltips.theme}
                    text={tooltips.theme}
                    clean
                    size='large'
                    onClick={toggleColorMode}
                    placement='left'
                  >
                    {colorMode === 'dark' ? (
                      <span role='img' aria-label='sun'>
                        <SunIconOutline />
                      </span>
                    ) : (
                      <span role='img' aria-label='moon'>
                        <MoonIconOutline />
                      </span>
                    )}
                  </IconButtonWithToolTip>
                  {!SKIP_AUTH && <Profile />}
                  {pathname === '/readonly' &&
                    !isAuthenticated &&
                    (!connectionStatus ? (
                      <SpotlightTarget id='loginbutton' hasPulse={true} indicatorVariant='border' ref={firstTourTarget}>
                        <Button type='button' fill='outlined' onClick={() => loginWithRedirect()}>
                          Login
                        </Button>
                      </SpotlightTarget>
                    ) : (
                      <Button type='button' fill='outlined' onClick={() => loginWithRedirect()}>
                        Login
                      </Button>
                    ))}
                </div>
              </div>
            </section>
          ) : (
            <section className='yungang-header__actions'>
              <div className='yungang-header__iconbar'>
                {!connectionStatus ? (
                  <Button
                    size={'medium'}
                    className={`${chatOnly ? '' : 'mr-2.5'}`}
                    onClick={() => {
                      if (setOpenConnection) {
                        setOpenConnection((prev) => ({ ...prev, openPopUp: true }));
                      }
                    }}
                  >
                    {buttonCaptions.connectToNeo4j}
                  </Button>
                ) : (
                  showDisconnectButton && (
                    <Button size={'medium'} className='mr-2.5' onClick={chatOnlyDisconnect}>
                      {buttonCaptions.disconnect}
                    </Button>
                  )
                )}
                {showBackButton && (
                  <IconButtonWithToolTip
                    onClick={onBackButtonClick}
                    clean
                    text='返回'
                    placement='bottom'
                    label='返回'
                    disabled={getIsLoading(messages)}
                  >
                    <ArrowLeftIconOutline />
                  </IconButtonWithToolTip>
                )}
                <IconButtonWithToolTip
                  label={tooltips.theme}
                  text={tooltips.theme}
                  clean
                  size='large'
                  onClick={toggleColorMode}
                  placement='bottom'
                >
                  {colorMode === 'dark' ? (
                    <span role='img' aria-label='sun'>
                      <SunIconOutline />
                    </span>
                  ) : (
                    <span role='img' aria-label='moon'>
                      <MoonIconOutline />
                    </span>
                  )}
                </IconButtonWithToolTip>
                <div ref={chatAnchor}>
                  <IconButtonWithToolTip
                    onClick={() => {
                      setShowChatModeOption(true);
                    }}
                    clean
                    text='聊天模式'
                    placement='bottom'
                    label='聊天模式'
                    disabled={!connectionStatus}
                  >
                    <RiChatSettingsLine />
                  </IconButtonWithToolTip>
                </div>
                <>
                  <IconButtonWithToolTip
                    text={tooltips.downloadChat}
                    aria-label='Download Chat'
                    clean
                    onClick={() =>
                      downloadClickHandler(
                        { conversation: messages },
                        downloadLinkRef,
                        'graph-builder-conversation.json'
                      )
                    }
                    disabled={!connectionStatus || messages.length === 1 || getIsLoading(messages)}
                    placement={chatOnly ? 'left' : 'bottom'}
                    label={tooltips.downloadChat}
                  >
                    <span ref={downloadLinkRef}></span>
                    <ArrowDownTrayIconOutline />
                  </IconButtonWithToolTip>
                  <>
                    <TextLink ref={downloadLinkRef} className='hidden!'>
                      ""
                    </TextLink>
                  </>
                </>
                <IconButtonWithToolTip
                  text={tooltips.clearChat}
                  aria-label='清除对话历史'
                  clean
                  onClick={deleteOnClick}
                  disabled={!connectionStatus || messages.length === 1 || getIsLoading(messages)}
                  placement={chatOnly ? 'left' : 'bottom'}
                  label={tooltips.clearChat}
                >
                  <TrashIconOutline />
                </IconButtonWithToolTip>
              </div>
            </section>
          )}
        </nav>
      </div>
      <ChatModeToggle
        closeHandler={(_, reason) => {
          if (reason.type === 'backdropClick') {
            setShowChatModeOption(false);
          }
        }}
        open={showChatModeOption}
        menuAnchor={chatAnchor}
        isRoot={false}
      />
    </>
  );
};
export default Header;
