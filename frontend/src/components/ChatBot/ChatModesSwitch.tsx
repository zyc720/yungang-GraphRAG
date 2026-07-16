import { Flex, IconButton } from '@neo4j-ndl/react';
import { ChevronLeftIconSolid, ChevronRightIconSolid } from '@neo4j-ndl/react/icons';
import TipWrapper from '../UI/TipWrapper';
import { capitalize, capitalizeWithPlus } from '../../utils/Utils';
import { chatModeReadableLables } from '../../utils/Constants';

export default function ChatModesSwitch({
  switchToOtherMode,
  currentModeIndex,
  modescount,
  currentMode,
  isFullScreen,
}: {
  switchToOtherMode: (index: number) => void;
  currentModeIndex: number;
  modescount: number;
  currentMode: string;
  isFullScreen: boolean;
}) {
  const readableMode = chatModeReadableLables[currentMode] ?? currentMode;
  const chatmodetoshow = readableMode.includes('+') ? capitalizeWithPlus(readableMode) : capitalize(readableMode);
  return (
    <Flex flexDirection='row' gap='1' alignItems='center'>
      <IconButton
        isDisabled={currentModeIndex === 0}
        size='small'
        isClean={true}
        onClick={() => switchToOtherMode(currentModeIndex - 1)}
        ariaLabel='left'
      >
        <ChevronLeftIconSolid className='n-size-token-4' />
      </IconButton>
      <TipWrapper tooltip={chatmodetoshow} placement='top'>
        <div
          className={`n-body-medium  ${!isFullScreen ? 'max-w-[50px] text-ellipsis text-nowrap overflow-hidden' : ''}`}
        >
          {chatmodetoshow}
        </div>
      </TipWrapper>
      <IconButton
        isDisabled={currentModeIndex === modescount - 1}
        size='small'
        isClean={true}
        onClick={() => switchToOtherMode(currentModeIndex + 1)}
        ariaLabel='right'
      >
        <ChevronRightIconSolid className='n-size-token-4' />
      </IconButton>
    </Flex>
  );
}
