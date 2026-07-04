import { useMemo, useRef, useState, useCallback, useEffect } from 'react';
import { Menu, Typography, IconButton, Avatar } from '@neo4j-ndl/react';
import { ChevronDownIconOutline } from '@neo4j-ndl/react/icons';
import { useAuth0 } from '@auth0/auth0-react';
import { getTokenLimits, TokenLimitsResponse } from '../../services/TokenLimits';
import { useCredentials } from '../../context/UserCredentials';
import { isNeo4jUser } from '../../utils/Utils';

export default function Profile() {
  const [showMenu, setShowOpen] = useState<boolean>(false);
  const [tokenLimits, setTokenLimits] = useState<TokenLimitsResponse | null>(null);
  const [isLoadingTokens, setIsLoadingTokens] = useState<boolean>(false);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const iconbtnRef = useRef<HTMLButtonElement | null>(null);
  const { user, isAuthenticated, isLoading, logout } = useAuth0();
  const { userCredentials, connectionStatus } = useCredentials();

  const fetchTokenLimits = useCallback(async () => {
    const effectiveEmail = user?.email ?? userCredentials?.email ?? '';
    const effectiveCreds = {
      ...userCredentials,
      email: effectiveEmail,
    };

    if (!effectiveCreds?.uri && !effectiveCreds?.email) {
      setTokenError('User credentials not available');
      return;
    }
    setIsLoadingTokens(true);
    setTokenError(null);
    try {
      const limits = await getTokenLimits(effectiveCreds);
      if (limits) {
        setTokenLimits(limits);
        setTokenError(null);
      } else {
        setTokenError('Failed to fetch token limits');
        setTokenLimits(null);
      }
    } catch (error) {
      setTokenError('Error loading token limits');
      setTokenLimits(null);
    } finally {
      setIsLoadingTokens(false);
    }
  }, [userCredentials, user?.email]);

  useEffect(() => {
    if (isAuthenticated && connectionStatus) {
      fetchTokenLimits();
    }
  }, [isAuthenticated, connectionStatus, user?.email, userCredentials?.email, fetchTokenLimits]);

  const settings = useMemo(() => {
    const isNeo4j = isNeo4jUser(user?.email);

    const getDailyTokensTitle = () => {
      if (isLoadingTokens) {
        return '每日 Token 用量: 加载中...';
      }
      if (!connectionStatus) {
        return '每日 Token 用量: 无数据库连接';
      }
      if (tokenError) {
        return '每日 Token 用量: 不可用';
      }
      const used = tokenLimits?.daily_used.toLocaleString() ?? '不可用';
      if (isNeo4j) {
        return `每日 Token 用量: ${used}`;
      }
      const limit = tokenLimits?.daily_limit.toLocaleString() ?? '不可用';
      return `每日 Token 用量: ${used} / ${limit}`;
    };

    const getMonthlyTokensTitle = () => {
      if (isLoadingTokens) {
        return '每月 Token 用量: 加载中...';
      }
      if (!connectionStatus) {
        return '每月 Token 用量: 无数据库连接';
      }
      if (tokenError) {
        return '每月 Token 用量: 不可用';
      }
      const used = tokenLimits?.monthly_used.toLocaleString() ?? '不可用';
      if (isNeo4j) {
        return `每月 Token 用量: ${used}`;
      }
      const limit = tokenLimits?.monthly_limit.toLocaleString() ?? '不可用';
      return `每月 Token 用量: ${used} / ${limit}`;
    };

    const tokenItems = [
      {
        title: getDailyTokensTitle(),
        onClick: () => {},
        disabled: true,
      },
      {
        title: getMonthlyTokensTitle(),
        onClick: () => {},
        disabled: true,
      },
      {
        title: '获取最新用量',
        onClick: () => {
          fetchTokenLimits();
        },
        disabled: isLoadingTokens,
      },
    ];

    const exhausted =
      !isNeo4j &&
      !isLoadingTokens &&
      !tokenError &&
      Boolean(tokenLimits) &&
      ((Number.isFinite(tokenLimits?.daily_limit) &&
        Number.isFinite(tokenLimits?.daily_used) &&
        (tokenLimits!.daily_limit as number) > 0 &&
        (tokenLimits!.daily_used as number) >= (tokenLimits!.daily_limit as number)) ||
        (Number.isFinite(tokenLimits?.monthly_limit) &&
          Number.isFinite(tokenLimits?.monthly_used) &&
          (tokenLimits!.monthly_limit as number) > 0 &&
          (tokenLimits!.monthly_used as number) >= (tokenLimits!.monthly_limit as number)));

    const items = [...tokenItems];

    if (exhausted) {
      items.push({
        title: '申请 Token 限额',
        onClick: () => {
          window.open('mailto:llm-graph-builder@neo4j.com', '_blank');
        },
        disabled: false,
      });
    }

    return [
      ...items,
      {
        title: '退出登录',
        onClick: () => {
          try {
            localStorage.removeItem('currentUserEmail');
            const existing = localStorage.getItem('neo4j.connection');
            if (existing) {
              const parsed = JSON.parse(existing);
              parsed.email = '';
              localStorage.setItem('neo4j.connection', JSON.stringify(parsed));
            }
          } catch (e) {
            console.warn('Failed to clear email on logout', e);
          }
          logout({ logoutParams: { returnTo: `${window.location.origin}/readonly` } });
        },
        disabled: false,
      },
    ];
  }, [tokenLimits, isLoadingTokens, tokenError, fetchTokenLimits, logout, user?.email, connectionStatus]);

  const handleClick = () => {
    setShowOpen(true);
  };
  const handleClose = useCallback(() => {
    setShowOpen(false);
  }, []);

  if (isLoading) {
    return <Avatar></Avatar>;
  }
  if (isAuthenticated) {
    return (
      <div className=' p-1.5 h-12 profile-container'>
        <>
          <Avatar
            className='md:flex hidden'
            name={user?.name?.charAt(0).toLocaleUpperCase()}
            size='large'
            type='letters'
            shape='square'
          />
          <div className='flex flex-col'>
            <Typography variant='body-medium' className='p-0.5'>
              {user?.name?.split('@')[0] ?? 'Jhon doe'}
            </Typography>

            <Typography variant='body-small' className='p-0.5'>
              {user?.email ?? 'john.doe@neo4j.com'}
            </Typography>
          </div>
          <IconButton ref={iconbtnRef} ariaLabel='settings' isClean onClick={handleClick}>
            <ChevronDownIconOutline />
          </IconButton>
          <Menu anchorRef={iconbtnRef} isOpen={showMenu} onClose={handleClose}>
            <Menu.Items>
              {settings.map((setting, index) => (
                <Menu.Item
                  key={`${setting.title}-${index}`}
                  onClick={() => !('disabled' in setting && setting.disabled) && setting.onClick()}
                  title={setting.title}
                  isDisabled={'disabled' in setting ? setting.disabled : false}
                />
              ))}
            </Menu.Items>
          </Menu>
        </>
      </div>
    );
  }
  return null;
}
