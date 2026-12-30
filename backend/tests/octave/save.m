function save(file, ~, name, ~)
% Octave cannot write MATLAB v7.3 files.
    content = evalin('caller', name);
    builtin('save', '-v7', file, '-struct', 'content');
end
