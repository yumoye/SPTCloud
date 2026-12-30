function writeVideo(~, frame)
    global frames
    assert(isa(frame, 'uint8'));
    frames{end+1} = frame;
end
