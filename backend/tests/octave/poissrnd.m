function r = poissrnd(l)
% In MATLAB, "rng" covers this function. In Octave it does not, so the seed comes from "rand".
    randp('state', floor(rand() * 2^32));
    r = randp(l);
end
