/* Add Games: requester wizard for user-owned Favorites. Requires AmigaOS 3.x. */
options results
numeric digits 12
signal on syntax
signal on halt
address command
work = ''
entry = ''
published = 0
capture = 'T:avs-add-games-' || pragma('ID') || '.out'
if ~show('L', 'rexxsupport.library') then
  if ~addlib('rexxsupport.library', 0, -30, 0) then exit 20
installed = ''
if ~exists('Saves:') then call fail 'The Saves: drive is not available.'
/* MakeDir is the lock: a second wizard must never remove another import. */
lock = 'Saves:CustomGames/.adding'
call ensure 'Saves:CustomGames'
'MakeDir 'quote(lock)' >NIL:'
if rc ~= 0 then call fail 'Another import is active. If it was interrupted, remove Saves:CustomGames/.adding and try again.'
work = lock
payload = work || '/game'
call ensure payload
call ensure 'Saves:Favorites'
kind = choice('Select a game to add to Favorites.', 'WHDLoad LhA|Installed WHDLoad|Amiga binary|Cancel')
if kind = 0 then signal cancelled
select
  when kind = 1 then source = pick('Select a WHDLoad LhA container', '', '', 'PATTERN "#?.lha"')
  when kind = 2 then source = pick('Select the game slave (its drawer will be copied)', '', '', 'PATTERN "#?.slave"')
  otherwise source = pick('Select an Amiga executable', '', '', '')
end
if source = '' then signal cancelled
call safe source
if ~exists(source) then call fail 'The selected file does not exist.'
base = basename(source)
if kind = 1 then do
  if translate(right(base, 4)) ~= '.LHA' then call fail 'Select an LhA WHDLoad container (.lha).'
  'LhA x -q 'quote(source)' 'quote(payload || '/')' >NIL:'
  if rc ~= 0 then call fail 'The archive could not be extracted. Check the archive and free space on Saves:.'
  slaves = ''
  call findslaves payload
  if slaves = '' then call fail 'No WHDLoad slave was found in the archive.'
  parse var slaves target '0a'x rest
  if rest ~= '' then do
    target = pick('Several slaves found - select one from this import', payload, '', 'PATTERN "#?.slave"')
    if target = '' then signal cancelled
    call safe target
    if translate(left(target, length(payload) + 1)) ~= translate(payload || '/') then
      call fail 'Choose a slave inside the extracted import drawer.'
  end
  base = left(base, length(base) - 4)
end
else do
  if kind = 2 then do
    if ~isslave(source) then call fail 'This file is not a WHDLoad slave.'
    base = left(base, max(1, length(base) - 6))
    copydrawer = 1
  end
  else do
    if ~open('probe', source, 'READ') then call fail 'Cannot read the selected executable.'
    header = readch('probe', 4)
    call close 'probe'
    if header ~= '000003f3'x then call fail 'Select an Amiga HUNK executable, or select a WHDLoad slave instead.'
    copydrawer = choice('Does the game need other files from its drawer?', 'Copy whole drawer|Binary only|Cancel')
    if copydrawer = 0 then signal cancelled
    copydrawer = (copydrawer = 1)
  end
  if copydrawer then do
    drawer = dirname(source)
    if right(drawer, 1) = ':' then call fail 'Put this game in its own drawer before importing it.'
    /* The source may not contain our destination (or Copy would recurse). */
    if translate(left(work || '/', length(drawer) + 1)) = translate(drawer || '/') then
      call fail 'Choose a game outside the custom-game storage drawer.'
    'Copy 'quote(drawer)' 'quote(payload)' ALL QUIET >NIL:'
    if rc ~= 0 then call fail 'Could not copy the game drawer. Check free space on Saves:.'
  end
  else do
    'Copy 'quote(source)' 'quote(payload || '/' || basename(source))' QUIET >NIL:'
    if rc ~= 0 then call fail 'Could not copy the executable. Check free space on Saves:.'
  end
  target = payload || '/' || basename(source)
end
if kind ~= 3 then
  if ~isslave(target) then call fail 'The selected file is not a WHDLoad slave.'
/* A save requester supplies an editable name; only its basename is used. */
do forever
  selected = pick('Name this Favorite (File field, up to 30 characters)', 'Saves:Favorites', base, 'SAVEMODE POSITIVE "Next"')
  if selected = '' then signal cancelled
  title = strip(basename(selected))
  call safe title
  if title = '' | title = '.' | title = '..' | length(title) > 30 then do
    call notice 'Use a name of 1 to 30 characters.'
    iterate
  end
  entry = 'Saves:Favorites/' || title
  collision = exists('Saves:CustomGames/' || title)
  files = showdir('Saves:Favorites', 'F', '0a'x)
  do while files ~= ''
    parse var files name '0a'x files
    upper = translate(name)
    prefix = translate(title)
    if left(upper, length(prefix) + 1) = prefix || '.' |,
       left(upper, length(prefix) + 1) = prefix || '-' then collision = 1
  end
  if ~collision then leave
  call notice 'That name is already in use. Choose a different Favorite name.'
end
/* Smaller artwork is centered and padded; pixels and palette are preserved. */
if ~ilbm('AVS:Favorites.iff', 0, 0, 8) then call fail 'Cannot read the active launcher thumbnail format.'
width = imagewidth
height = imageheight
planes = imagedepth
images = 0
do i = 1 to 4
  image = pick('Optional image ' || i || '/4: up to ' || width || 'x' || height || ' IFF (Cancel finishes)', '', '', 'PATTERN "#?.iff"')
  if image = '' then leave
  call safe image
  stagedimage = work || '/.image-' || (images + 1)
  if ~ilbm(image, width, height, planes, stagedimage) then do
    if imagewriteerror then call fail 'Cannot save the padded image. Check free space on Saves:.'
    call notice 'Use an ordinary ILBM IFF no larger than ' || width || 'x' || height || ' pixels, with at most ' || (2 ** planes) || ' colors. HAM and EHB are not supported.'
    i = i - 1
    iterate
  end
  images = images + 1
  if imagewidth = width & imageheight = height then do
    'Copy 'quote(image)' 'quote(stagedimage)' QUIET >NIL:'
    if rc ~= 0 then call fail 'Could not copy the image.'
  end
end
if choice('Add "' || title || '" to Favorites with ' || images || ' images?', 'Add game|Cancel') ~= 1 then signal cancelled
/* Publish the .run last so partially imported entries are never launchable. */
relative = substr(target, length(payload) + 2)
installed = 'Saves:CustomGames/' || title
target = installed || '/' || relative
script = 'FailAt 21' || '0a'x || 'CD ' || quote(dirname(target)) || '0a'x
script = script || 'IF WARN' || '0a'x || '  Quit 20' || '0a'x || 'ENDIF' || '0a'x
if kind = 3 then script = script || quote(target) || '0a'x
else script = script || 'WHDLoad ' || quote(target) || ' PRELOAD' || '0a'x
if ~open('launch', work || '/.launch', 'WRITE') then call fail 'Cannot write the launcher.'
written = writech('launch', script)
call close 'launch'
if written ~= length(script) then call fail 'Cannot save the launcher. Check free space.'
if ~open('note', work || '/.note', 'WRITE') then call fail 'Cannot write game information.'
text = title || '0a0a'x || 'Custom game stored on Saves:.' || '0a'x
written = writech('note', text)
call close 'note'
if written ~= length(text) then call fail 'Cannot save game information.'
'Rename 'quote(payload)' 'quote(installed)' >NIL:'
if rc ~= 0 then call fail 'Cannot install this game. Check Saves: and choose an unused name.'
published = 1
do i = 1 to images
  suffix = '.iff'
  if i > 1 then suffix = '-' || i || '.iff'
  'Rename 'quote(work || '/.image-' || i)' 'quote(entry || suffix)' >NIL:'
  if rc ~= 0 then call fail 'Could not install the image.'
end
'Rename 'quote(work || '/.note')' 'quote(entry || '.txt')' >NIL:'
if rc ~= 0 then call fail 'Could not install game information.'
'Rename 'quote(work || '/.launch')' 'quote(entry || '.run')' >NIL:'
if rc ~= 0 then call fail 'Could not install the Favorite.'
published = 0
call cleanup
call notice 'Game added. Open Favorites in AmigaVision to play. The game and images are stored on Saves:.'
address command 'Delete 'quote(capture)' QUIET >NIL:'
exit 0

pick: procedure expose capture work entry published installed
  parse arg title, drawer, file, extra
  command = 'RequestFile TITLE ' || quote(title) || ' NOICONS ' || extra
  if drawer ~= '' then command = command || ' ' || quote(drawer)
  if file ~= '' then command = command || ' FILE ' || quote(file)
  address command command || ' >' || quote(capture)
  status = rc
  answer = ''
  if open('answer', capture, 'READ') then do
    answer = strip(readln('answer'))
    call close 'answer'
  end
  if status ~= 0 then return ''
  if left(answer, 1) = '"' & right(answer, 1) = '"' then answer = substr(answer, 2, length(answer) - 2)
  return answer

choice: procedure expose capture work entry published installed
  parse arg message, gadgets
  address command 'RequestChoice "Add Games" 'quote(message)' 'quote(gadgets)' >'quote(capture)
  if ~open('answer', capture, 'READ') then return 0
  answer = strip(readln('answer'))
  call close 'answer'
  if ~datatype(answer, 'W') then return 0
  return answer

notice: procedure expose capture work entry published installed
  parse arg message
  call choice message, 'OK'
  return

/* All selected paths must be literal AmigaDOS arguments, including in .run. */
safe:
  parse arg value
  do c = 1 to length(value)
    if c2d(substr(value, c, 1)) < 32 | c2d(substr(value, c, 1)) = 127 then
      call fail 'Control characters are not supported in names.'
  end
  if pos('//', value) > 0 then call fail 'Choose a direct path without parent-drawer shortcuts (//).'
  if verify(value, '*"$`', 'M') > 0 then
    call fail 'Names containing *, quotes, $, backticks or control characters are not supported.'
  return

quote: procedure expose work entry published installed capture
  parse arg value
  result = ''
  do q = 1 to length(value)
    ch = substr(value, q, 1)
    if ch = '*' | ch = '"' then result = result || '*'
    result = result || ch
  end
  return '"' || result || '"'

basename: procedure expose work entry published installed capture
  parse arg path
  return substr(path, max(lastpos('/', path), lastpos(':', path)) + 1)

dirname: procedure expose work entry published installed capture
  parse arg path
  cut = lastpos('/', path)
  if cut > 0 then return left(path, cut - 1)
  return left(path, lastpos(':', path))

ensure:
  parse arg directory
  if exists(directory) then return
  address command 'MakeDir 'quote(directory)' >NIL:'
  if rc ~= 0 then call fail 'Cannot create storage on Saves:. Check free space and write protection.'
  return

findslaves: procedure expose slaves capture work entry published installed
  parse arg directory
  files = showdir(directory, 'F', '0a'x)
  do while files ~= ''
    parse var files name '0a'x files
    call safe directory || '/' || name
    if translate(right(name, 6)) = '.SLAVE' then
      if isslave(directory || '/' || name) then slaves = slaves || directory || '/' || name || '0a'x
  end
  dirs = showdir(directory, 'D', '0a'x)
  do while dirs ~= ''
    parse var dirs name '0a'x dirs
    call safe directory || '/' || name
    call findslaves directory || '/' || name
  end
  return

isslave: procedure expose work entry published installed capture
  parse arg path
  if ~open('slave', path, 'READ') then return 0
  header = readch('slave', 12)
  call close 'slave'
  return substr(header, 5, 8) = 'WHDLOADS'

/* Walk bounded FORM chunks; reject truncated, HAM/EHB and unsupported ILBMs. */
ilbm: procedure expose imagewidth imageheight imagedepth imagewriteerror work entry published installed capture
  parse arg path, wantedwidth, wantedheight, maxdepth, output
  imagewriteerror = 0
  if ~open('iff', path, 'READ') then return 0
  valid = 0
  header = readch('iff', 12)
  if length(header) = 12 then do
    if left(header, 4) = 'FORM' & right(header, 4) = 'ILBM' then do
      endpos = c2d(substr(header, 5, 4)) + 8
      actual = seek('iff', 0, 'END')
      call seek 'iff', 12, 'BEGIN'
      bmhd = 0; cmap = 0; body = 0; normal = 1
      palette = ''; bitmapheader = ''; modebytes = '00000000'x
      if endpos = actual then do while seek('iff', 0, 'CURRENT') + 8 <= endpos
        chunk = readch('iff', 8)
        size = c2d(right(chunk, 4))
        if size < 0 then do
          normal = 0
          leave
        end
        next = seek('iff', 0, 'CURRENT') + size + (size // 2)
        if next > endpos then do
          normal = 0
          leave
        end
        select
          when left(chunk, 4) = 'BMHD' & size = 20 then do
            if bmhd then normal = 0
            data = readch('iff', 20)
            bitmapheader = data
            imagewidth = c2d(substr(data, 1, 2))
            imageheight = c2d(substr(data, 3, 2))
            imagedepth = c2d(substr(data, 9, 1))
            bmhd = imagewidth > 0 & imageheight > 0 & imagedepth > 0 & imagedepth <= maxdepth
            if c2d(substr(data, 10, 1)) > 1 | c2d(substr(data, 11, 1)) > 1 then normal = 0
            if wantedwidth > 0 then bmhd = bmhd & imagewidth <= wantedwidth & imageheight <= wantedheight
          end
          when left(chunk, 4) = 'CAMG' & size = 4 then do
            modebytes = readch('iff', 4)
            mode = c2d(modebytes)
            if (mode // 4096) >= 2048 | (mode // 256) >= 128 then normal = 0
          end
          when left(chunk, 4) = 'CMAP' then do
            if cmap then normal = 0
            cmap = size >= 3 & size <= 768 & (size // 3) = 0
            if cmap then palette = readch('iff', size)
          end
          when left(chunk, 4) = 'BODY' then do
            if body then normal = 0
            body = size > 0
            bodyposition = seek('iff', 0, 'CURRENT')
            bodysize = size
          end
          when left(chunk, 4) = 'PCHG' | left(chunk, 4) = 'SHAM' | left(chunk, 4) = 'CTBL' then normal = 0
          otherwise nop
        end
        call seek 'iff', next, 'BEGIN'
      end
      valid = bmhd & cmap & body & normal & seek('iff', 0, 'CURRENT') = endpos
    end
  end
  if valid & output ~= '' then do
    if imagewidth < wantedwidth | imageheight < wantedheight then do
      call seek 'iff', bodyposition, 'BEGIN'
      status = padiff(output, wantedwidth, wantedheight, bitmapheader, palette, modebytes, bodyposition + bodysize)
      valid = (status = 1)
      imagewriteerror = (status = -1)
    end
  end
  call close 'iff'
  return valid

/* Decode one bounded plane row at a time; write an ordinary uncompressed ILBM.
   Bit-string conversion handles centering at any pixel, including odd widths.
   The darkest existing palette entry supplies the border (no color changes). */
padiff: procedure expose work entry published installed capture
  parse arg output, canvaswidth, canvasheight, bitmapheader, palette, modebytes, bodyend
  sourcewidth = c2d(substr(bitmapheader, 1, 2))
  sourceheight = c2d(substr(bitmapheader, 3, 2))
  depth = c2d(substr(bitmapheader, 9, 1))
  masking = c2d(substr(bitmapheader, 10, 1))
  compression = c2d(substr(bitmapheader, 11, 1))
  rowbytes = ((sourcewidth + 15) % 16) * 2
  outbytes = ((canvaswidth + 15) % 16) * 2
  planeend = depth + masking
  leftpad = (canvaswidth - sourcewidth) % 2
  toppad = (canvasheight - sourceheight) % 2
  border = 0; darkest = 766
  do color = 0 to min((length(palette) % 3), 2 ** depth) - 1
    rgb = substr(palette, color * 3 + 1, 3)
    brightness = c2d(substr(rgb, 1, 1)) + c2d(substr(rgb, 2, 1)) + c2d(substr(rgb, 3, 1))
    if brightness < darkest then do
      darkest = brightness
      border = color
    end
  end
  do plane = 0 to planeend - 1
    bit = (border % (2 ** plane)) // 2
    if plane = depth then bit = 0
    fillbits.plane = copies(bit, canvaswidth)
    fillrow.plane = b2c(fillbits.plane || copies('0', outbytes * 8 - canvaswidth))
  end
  bitmapheader = wordbytes(canvaswidth) || wordbytes(canvasheight) || '00000000'x ||,
    substr(bitmapheader, 9, 2) || '0000'x || substr(bitmapheader, 13, 4) ||,
    wordbytes(canvaswidth) || wordbytes(canvasheight)
  bodylength = outbytes * canvasheight * planeend
  metabytes = 'ILBM' || iffchunk('BMHD', bitmapheader) || iffchunk('CMAP', palette) || iffchunk('CAMG', modebytes)
  header = 'FORM' || longbytes(length(metabytes) + 8 + bodylength) || metabytes || 'BODY' || longbytes(bodylength)
  if ~open('padded', output, 'WRITE') then return -1
  status = 1
  if writech('padded', header) ~= length(header) then status = -1
  do y = 0 to canvasheight - 1 while status = 1
    do plane = 0 to planeend - 1 while status = 1
      row = fillrow.plane
      if y >= toppad & y < toppad + sourceheight then do
        decoded = planrow(rowbytes, compression, bodyend)
        if length(decoded) ~= rowbytes then do
          status = 0
          leave
        end
        bits = left(fillbits.plane, leftpad) || left(c2b(decoded), sourcewidth) ||,
          substr(fillbits.plane, leftpad + sourcewidth + 1)
        row = b2c(bits || copies('0', outbytes * 8 - canvaswidth))
      end
      if writech('padded', row) ~= outbytes then status = -1
    end
  end
  /* ByteRun1 permits no-op bytes; no other surplus BODY data is accepted. */
  if status = 1 then do
    do while compression = 1 & seek('iff', 0, 'CURRENT') < bodyend
      if readch('iff', 1) ~= '80'x then do
        status = 0
        leave
      end
    end
    if seek('iff', 0, 'CURRENT') ~= bodyend then status = 0
  end
  call close 'padded'
  if status ~= 1 then address command 'Delete 'quote(output)' QUIET >NIL:'
  return status

planrow: procedure expose work entry published installed capture
  parse arg rowbytes, compression, bodyend
  if compression = 0 then do
    if seek('iff', 0, 'CURRENT') + rowbytes > bodyend then return ''
    return readch('iff', rowbytes)
  end
  row = ''
  do while length(row) < rowbytes
    if seek('iff', 0, 'CURRENT') >= bodyend then return ''
    control = c2d(readch('iff', 1))
    if control < 128 then do
      count = control + 1
      if length(row) + count > rowbytes | seek('iff', 0, 'CURRENT') + count > bodyend then return ''
      row = row || readch('iff', count)
    end
    else if control > 128 then do
      count = 257 - control
      if length(row) + count > rowbytes | seek('iff', 0, 'CURRENT') >= bodyend then return ''
      row = row || copies(readch('iff', 1), count)
    end
  end
  return row

wordbytes: procedure expose work entry published installed capture
  return right(d2c(arg(1)), 2, '00'x)

longbytes: procedure expose work entry published installed capture
  return right(d2c(arg(1)), 4, '00'x)

iffchunk: procedure expose work entry published installed capture
  parse arg tag, data
  return tag || longbytes(length(data)) || data || copies('00'x, length(data) // 2)

cleanup:
  /* Release DOS file locks before deleting an interrupted conversion. */
  do overstreams = 1 to 7
    handle = word('launch note probe iff padded answer slave', overstreams)
    if handle ~= '' then call close handle
  end
  if published & entry ~= '' then do
    address command 'Delete 'quote(installed)' ALL QUIET >NIL:'
    address command 'Delete 'quote(entry || '.run')' 'quote(entry || '.txt')' 'quote(entry || '.iff')' QUIET >NIL:'
    do n = 2 to 4
      address command 'Delete 'quote(entry || '-' || n || '.iff')' QUIET >NIL:'
    end
  end
  if work ~= '' then address command 'Delete 'quote(work)' ALL QUIET >NIL:'
  work = ''
  address command 'Delete 'quote(capture)' QUIET >NIL:'
  return

fail:
  parse arg message
  call cleanup
  call notice message
  address command 'Delete 'quote(capture)' QUIET >NIL:'
  exit 20

syntax:
  call fail 'The import stopped because of a script or file error. No new Favorite was kept.'

halt:
cancelled:
  call cleanup
  exit 0
